terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

locals {
  build_dir = "${path.module}/build"

  lambda_assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })

  all_lambda_role_names = [
    aws_iam_role.lightweight_lambda.name,
    aws_iam_role.classifier_lambda.name,
    aws_iam_role.parallel_lambda.name,
    aws_iam_role.textract_lambda.name,
    aws_iam_role.process_document_lambda.name,
  ]

  s3_lambda_role_names = [
    aws_iam_role.classifier_lambda.name,
    aws_iam_role.parallel_lambda.name,
    aws_iam_role.textract_lambda.name,
    aws_iam_role.process_document_lambda.name,
  ]
}

# =============================================================================
# Lambda Layer — shared project code + dependencies
# Built by `make build-lambda-artifacts`
# =============================================================================
resource "aws_lambda_layer_version" "bluetail" {
  layer_name          = "${var.name}-bluetail"
  filename            = "${local.build_dir}/bluetail_layer.zip"
  source_code_hash    = filebase64sha256("${local.build_dir}/bluetail_layer.zip")
  compatible_runtimes = ["python3.12"]
}

# =============================================================================
# Shared policies
# =============================================================================

# SQS progress queue — attached to all Lambda roles
resource "aws_iam_policy" "lambda_sqs_send" {
  count = var.progress_queue_arn != "" ? 1 : 0
  name  = "${var.name}-lambda-sqs-send"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage"]
      Resource = [var.progress_queue_arn]
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "lambda_sqs_send" {
  count      = var.progress_queue_arn != "" ? length(local.all_lambda_role_names) : 0
  role       = local.all_lambda_role_names[count.index]
  policy_arn = aws_iam_policy.lambda_sqs_send[0].arn
}

# S3 pipeline bucket — attached to all roles except lightweight (preprocess)
resource "aws_iam_policy" "lambda_s3" {
  name = "${var.name}-lambda-s3"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:HeadObject", "s3:CopyObject"]
        Resource = "${var.s3_bucket_arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = var.s3_bucket_arn
      }
    ]
  })
  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "lambda_s3" {
  count      = length(local.s3_lambda_role_names)
  role       = local.s3_lambda_role_names[count.index]
  policy_arn = aws_iam_policy.lambda_s3.arn
}

# =============================================================================
# Role 1: Lightweight — CloudWatch Logs only (preprocess)
# =============================================================================
resource "aws_iam_role" "lightweight_lambda" {
  name               = "${var.name}-preprocess-lambda-role"
  assume_role_policy = local.lambda_assume_role_policy
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "lightweight_basic" {
  role       = aws_iam_role.lightweight_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# =============================================================================
# Role 2: Bedrock — classify_report
# =============================================================================
resource "aws_iam_role" "classifier_lambda" {
  name               = "${var.name}-classifier-lambda-role"
  assume_role_policy = local.lambda_assume_role_policy
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "classifier_basic" {
  role       = aws_iam_role.classifier_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "classifier_bedrock" {
  name = "${var.name}-classifier-bedrock"
  role = aws_iam_role.classifier_lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["bedrock:InvokeModel"]
      Resource = [
        "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku*",
        "arn:aws:bedrock:*:*:inference-profile/us.anthropic.claude-haiku*"
      ]
    }]
  })
}

# =============================================================================
# Role 3: Parallel Lambdas (build_manifest, split_batches, aggregate_results)
# =============================================================================
resource "aws_iam_role" "parallel_lambda" {
  name               = "${var.name}-parallel-lambda-role"
  assume_role_policy = local.lambda_assume_role_policy
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "parallel_basic" {
  role       = aws_iam_role.parallel_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# =============================================================================
# Role 4: Textract + DynamoDB — run_textract
# =============================================================================
resource "aws_iam_role" "textract_lambda" {
  name               = "${var.name}-textract-lambda-role"
  assume_role_policy = local.lambda_assume_role_policy
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "textract_basic" {
  role       = aws_iam_role.textract_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "textract_api" {
  name = "${var.name}-textract-api"
  role = aws_iam_role.textract_lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "textract:StartDocumentAnalysis",
        "textract:StartDocumentTextDetection",
        "textract:GetDocumentAnalysis",
        "textract:GetDocumentTextDetection"
      ]
      Resource = ["*"]
    }]
  })
}

resource "aws_iam_role_policy" "textract_dynamodb" {
  count = var.textract_cache_table_arn != "" ? 1 : 0
  name  = "${var.name}-textract-dynamodb"
  role  = aws_iam_role.textract_lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:GetItem", "dynamodb:PutItem"]
      Resource = [var.textract_cache_table_arn]
    }]
  })
}

# =============================================================================
# Role 5: Bedrock — process_document
# =============================================================================
resource "aws_iam_role" "process_document_lambda" {
  name               = "${var.name}-process-document-lambda-role"
  assume_role_policy = local.lambda_assume_role_policy
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "process_document_basic" {
  role       = aws_iam_role.process_document_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "process_document_bedrock" {
  name = "${var.name}-process-document-bedrock"
  role = aws_iam_role.process_document_lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      Resource = [
        "arn:aws:bedrock:*::foundation-model/anthropic.claude-*",
        "arn:aws:bedrock:*:*:inference-profile/*anthropic.claude-*",
        "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
        "arn:aws:bedrock:*:*:inference-profile/*amazon.nova-*"
      ]
    }]
  })
}

# =============================================================================
# Lambda Functions
# =============================================================================

# --- Preprocess (s3_path_resolver) ---
resource "aws_lambda_function" "preprocess" {
  filename         = "${local.build_dir}/s3_path_resolver.zip"
  function_name    = "${var.name}-preprocess"
  role             = aws_iam_role.lightweight_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/s3_path_resolver.zip")
  runtime          = "python3.12"
  timeout          = 10
  memory_size      = 128
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      PROGRESS_QUEUE_URL = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- ClassifyReport ---
resource "aws_lambda_function" "classify_report" {
  filename         = "${local.build_dir}/classify_report.zip"
  function_name    = "${var.name}-classify-report"
  role             = aws_iam_role.classifier_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/classify_report.zip")
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 256
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      PROGRESS_QUEUE_URL = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- RunTextract ---
resource "aws_lambda_function" "run_textract" {
  filename         = "${local.build_dir}/run_textract.zip"
  function_name    = "${var.name}-run-textract"
  role             = aws_iam_role.textract_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/run_textract.zip")
  runtime          = "python3.12"
  timeout          = 900
  memory_size      = 2048
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      TEXTRACT_CACHE_TABLE_NAME = var.textract_cache_table_name
      TEXTRACT_FEATURES         = var.textract_features
      TEXTRACT_CACHE_VERSION    = tostring(var.textract_cache_version)
      PROGRESS_QUEUE_URL        = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- BuildManifest ---
resource "aws_lambda_function" "build_manifest" {
  filename         = "${local.build_dir}/build_manifest.zip"
  function_name    = "${var.name}-build-manifest"
  role             = aws_iam_role.parallel_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/build_manifest.zip")
  runtime          = "python3.12"
  timeout          = 300
  memory_size      = 2048
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      PROGRESS_QUEUE_URL = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- SplitBatches ---
resource "aws_lambda_function" "split_batches" {
  filename         = "${local.build_dir}/split_batches.zip"
  function_name    = "${var.name}-split-batches"
  role             = aws_iam_role.parallel_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/split_batches.zip")
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 128
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      MAX_CONCURRENCY_CAP = tostring(var.split_batches_max_concurrency_cap)
      PROGRESS_QUEUE_URL  = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- AggregateResults ---
resource "aws_lambda_function" "aggregate_results" {
  filename         = "${local.build_dir}/aggregate_results.zip"
  function_name    = "${var.name}-aggregate-results"
  role             = aws_iam_role.parallel_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/aggregate_results.zip")
  runtime          = "python3.12"
  timeout          = 300
  memory_size      = 512
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      VALIDATION_CONFIDENCE_THRESHOLD = tostring(var.validation_confidence_threshold)
      PROGRESS_QUEUE_URL              = var.progress_queue_url
    }
  }

  tags = var.tags
}

# --- ProcessDocument ---
resource "aws_lambda_function" "process_document" {
  filename         = "${local.build_dir}/process_document.zip"
  function_name    = "${var.name}-process-document"
  role             = aws_iam_role.process_document_lambda.arn
  handler          = "handler.handler"
  source_code_hash = filebase64sha256("${local.build_dir}/process_document.zip")
  runtime          = "python3.12"
  timeout          = 900
  memory_size      = 3072
  layers           = [aws_lambda_layer_version.bluetail.arn]

  environment {
    variables = {
      EXTRACTION_PROFILE = var.extraction_profile
      PROGRESS_QUEUE_URL = var.progress_queue_url
    }
  }

  tags = var.tags
}
