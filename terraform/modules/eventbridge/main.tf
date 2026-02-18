terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

data "aws_caller_identity" "current" {}

# =============================================================================
# Enable S3 Event Notifications to EventBridge
# =============================================================================
resource "aws_s3_bucket_notification" "main" {
  bucket      = var.source_bucket_name
  eventbridge = true
}

# =============================================================================
# IAM Role for EventBridge to invoke Step Functions
# =============================================================================
resource "aws_iam_role" "eventbridge" {
  name = "${var.name}-eventbridge-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "events.amazonaws.com"
      }
    }]
  })

  tags = {
    Name = "${var.name}-eventbridge-role"
  }
}

resource "aws_iam_role_policy" "eventbridge" {
  name = "${var.name}-eventbridge-policy"
  role = aws_iam_role.eventbridge.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "states:StartExecution"
      Resource = var.state_machine_arn
    }]
  })
}

# =============================================================================
# EventBridge Rule - Trigger on S3 PDF uploads
# =============================================================================
resource "aws_cloudwatch_event_rule" "s3_upload" {
  name        = "${var.name}-s3-upload"
  description = "Trigger pipeline when PDF uploaded to S3"

  event_pattern = jsonencode({
    source      = ["aws.s3"]
    detail-type = ["Object Created"]
    detail = {
      bucket = {
        name = [var.source_bucket_name]
      }
      object = {
        key = [{
          wildcard = "*/*/${var.input_prefix}/*.pdf"
        }]
      }
    }
  })

  tags = {
    Name = "${var.name}-s3-upload"
  }
}

# =============================================================================
# EventBridge Target - Step Functions
# =============================================================================
resource "aws_cloudwatch_event_target" "step_functions" {
  rule      = aws_cloudwatch_event_rule.s3_upload.name
  target_id = "step-functions"
  arn       = var.state_machine_arn
  role_arn  = aws_iam_role.eventbridge.arn

  # Transform the S3 event into Step Functions input
  input_transformer {
    input_paths = {
      bucket = "$.detail.bucket.name"
      key    = "$.detail.object.key"
    }
    input_template = <<EOF
{
  "bucket": <bucket>,
  "key": <key>,
  "report_id": <key>
}
EOF
  }

  dead_letter_config {
    arn = aws_sqs_queue.dlq.arn
  }
}

# =============================================================================
# Dead Letter Queue for failed events
# EventBridge retries for ~24h with backoff. If still failing, events go here
# so they're not lost and can be debugged/replayed later.
# =============================================================================
resource "aws_sqs_queue" "dlq" {
  name                      = "${var.name}-eventbridge-dlq"
  message_retention_seconds = 1209600 # 14 days

  tags = {
    Name = "${var.name}-eventbridge-dlq"
  }
}

resource "aws_sqs_queue_policy" "dlq" {
  queue_url = aws_sqs_queue.dlq.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.dlq.arn
      Condition = {
        ArnEquals = {
          "aws:SourceArn" = aws_cloudwatch_event_rule.s3_upload.arn
        }
      }
    }]
  })
}
