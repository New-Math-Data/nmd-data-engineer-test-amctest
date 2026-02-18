# =============================================================================
# Account / Provider
# =============================================================================
variable "aws_region" {
  description = "AWS region to deploy resources into"
  type        = string
}

variable "aws_profile" {
  description = "AWS CLI profile to use for deployment"
  type        = string
}

variable "tags" {
  description = "Tags applied to all resources via provider default_tags"
  type        = map(string)
}

# =============================================================================
# S3 Buckets
# =============================================================================
variable "s3_bucket_name" {
  description = "Primary S3 bucket for pipeline input/output"
  type        = string
}

variable "s3_local_testing_bucket_name" {
  description = "S3 bucket for local Docker-based testing"
  type        = string
}

# =============================================================================
# Pipeline Tuning
# =============================================================================
variable "split_batches_max_concurrency_cap" {
  description = "Max concurrent Lambda invocations per Distributed Map run"
  type        = number
  default     = 50
}

variable "super_batch_size" {
  description = "Pages per super-batch for parallel processing"
  type        = number
  default     = 20
}

# =============================================================================
# Extraction / Model
# =============================================================================
variable "extraction_profile" {
  description = "Extraction profile name from config/extraction_profiles.yaml"
  type        = string
  default     = "default"
}

# =============================================================================
# Textract
# =============================================================================
variable "textract_features" {
  description = "Comma-separated Textract features (TABLES,FORMS,LAYOUT)"
  type        = string
  default     = "TABLES,FORMS,LAYOUT"
}

variable "textract_cache_version" {
  description = "Cache version — bump to invalidate all cached Textract results"
  type        = number
  default     = 1
}

# =============================================================================
# Validation
# =============================================================================
variable "validation_confidence_threshold" {
  description = "Confidence threshold for aggregate_results validation (0.0–1.0)"
  type        = number
  default     = 0.6

  validation {
    condition     = var.validation_confidence_threshold >= 0 && var.validation_confidence_threshold <= 1
    error_message = "Must be between 0.0 and 1.0."
  }
}
