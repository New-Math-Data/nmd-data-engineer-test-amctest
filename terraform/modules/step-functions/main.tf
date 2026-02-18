terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# =============================================================================
# IAM Role for Step Functions
# =============================================================================
resource "aws_iam_role" "step_functions" {
  name = "${var.name}-step-functions-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "states.amazonaws.com"
      }
    }]
  })

  tags = {
    Name = "${var.name}-step-functions-role"
  }
}

resource "aws_iam_role_policy" "step_functions" {
  name = "${var.name}-step-functions-policy"
  role = aws_iam_role.step_functions.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogDelivery",
          "logs:GetLogDelivery",
          "logs:UpdateLogDelivery",
          "logs:DeleteLogDelivery",
          "logs:ListLogDeliveries",
          "logs:PutResourcePolicy",
          "logs:DescribeResourcePolicies",
          "logs:DescribeLogGroups"
        ]
        Resource = ["*"]
      },
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = var.preprocess_lambda_arn
      },
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = var.classify_report_lambda_arn
      },
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = var.run_textract_lambda_arn
      },
      # Parallel processing Lambda permissions
      {
        Effect = "Allow"
        Action = "lambda:InvokeFunction"
        Resource = compact([
          var.build_manifest_lambda_arn,
          var.split_batches_lambda_arn,
          var.aggregate_results_lambda_arn,
          var.process_document_lambda_arn
        ])
      },
      {
        Effect = "Allow"
        Action = [
          "states:StartExecution",
          "states:DescribeExecution",
          "states:StopExecution"
        ]
        Resource = aws_sfn_state_machine.main.arn
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = var.progress_queue_arn != "" ? [var.progress_queue_arn] : []
      }
    ]
  })
}

# =============================================================================
# CloudWatch Log Group for Step Functions
# =============================================================================
resource "aws_cloudwatch_log_group" "step_functions" {
  name              = "/aws/stepfunctions/${var.name}"
  retention_in_days = 7

  tags = {
    Name = "${var.name}-step-functions-logs"
  }
}

# =============================================================================
# Step Functions State Machine
# Pipeline: S3 Upload -> Textract -> Process -> Done
# =============================================================================
resource "aws_sfn_state_machine" "main" {
  name     = "${var.name}-pipeline"
  role_arn = aws_iam_role.step_functions.arn

  definition = templatefile("${path.module}/state_machine.asl.json", {
    preprocess_lambda_arn        = var.preprocess_lambda_arn
    classify_report_lambda_arn   = var.classify_report_lambda_arn
    run_textract_lambda_arn      = var.run_textract_lambda_arn
    build_manifest_lambda_arn    = var.build_manifest_lambda_arn
    split_batches_lambda_arn     = var.split_batches_lambda_arn
    aggregate_results_lambda_arn = var.aggregate_results_lambda_arn
    process_document_lambda_arn  = var.process_document_lambda_arn
    super_batch_size             = var.super_batch_size
    progress_queue_url           = var.progress_queue_url
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.step_functions.arn}:*"
    include_execution_data = true
    level                  = "ALL"
  }

  tags = {
    Name = "${var.name}-pipeline"
  }
}
