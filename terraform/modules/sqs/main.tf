terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# =============================================================================
# SQS FIFO Queue - Job Progress Tracking
# =============================================================================
resource "aws_sqs_queue" "progress_dlq" {
  name       = "${var.name}-job-progress-dlq.fifo"
  fifo_queue = true

  message_retention_seconds = 1209600 # 14 days

  tags = {
    Name = "${var.name}-job-progress-dlq"
  }
}

resource "aws_sqs_queue" "progress" {
  name       = "${var.name}-job-progress.fifo"
  fifo_queue = true

  content_based_deduplication = false  # We supply explicit dedup IDs
  message_retention_seconds   = 604800 # 7 days
  visibility_timeout_seconds  = 30

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.progress_dlq.arn
    maxReceiveCount     = 5
  })

  tags = {
    Name = "${var.name}-job-progress"
  }
}
