variable "name" {
  description = "Name prefix for resources"
  type        = string
}

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

variable "aws_region" {
  description = "AWS region — used to scope IAM resource ARNs"
  type        = string
}

# =============================================================================
# S3
# =============================================================================
variable "s3_bucket_arn" {
  description = "ARN of the S3 bucket for pipeline Lambdas"
  type        = string
}

# =============================================================================
# SQS — Progress Tracking
# =============================================================================
variable "progress_queue_url" {
  description = "URL of the SQS FIFO queue for job progress events"
  type        = string
  default     = ""
}

variable "progress_queue_arn" {
  description = "ARN of the SQS FIFO queue (for IAM policy)"
  type        = string
  default     = ""
}

# =============================================================================
# DynamoDB — Textract Cache
# =============================================================================
variable "textract_cache_table_arn" {
  description = "ARN of the DynamoDB table for Textract cross-job cache"
  type        = string
  default     = ""
}

variable "textract_cache_table_name" {
  description = "Name of the DynamoDB table for Textract cross-job cache"
  type        = string
  default     = ""
}

# =============================================================================
# Lambda Environment Variables (the "knobs")
# =============================================================================
variable "extraction_profile" {
  description = "Extraction profile name for process_document Lambda"
  type        = string
  default     = "default"
}

variable "split_batches_max_concurrency_cap" {
  description = "Default max concurrency cap for split_batches"
  type        = number
  default     = 50
}

variable "textract_features" {
  description = "Comma-separated Textract features"
  type        = string
  default     = "TABLES,FORMS,LAYOUT"
}

variable "textract_cache_version" {
  description = "Cache version — bump to invalidate cached Textract results"
  type        = number
  default     = 1
}

variable "validation_confidence_threshold" {
  description = "Confidence threshold for aggregate_results validation (0.0–1.0)"
  type        = number
  default     = 0.6

  validation {
    condition     = var.validation_confidence_threshold >= 0 && var.validation_confidence_threshold <= 1
    error_message = "Must be between 0.0 and 1.0."
  }
}
