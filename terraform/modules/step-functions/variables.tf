variable "name" {
  description = "Name prefix for Step Functions resources"
  type        = string
}

variable "preprocess_lambda_arn" {
  description = "ARN of the preprocessing Lambda function"
  type        = string
}

variable "classify_report_lambda_arn" {
  description = "ARN of the ClassifyReport Lambda function"
  type        = string
}

# Parallel processing Lambda ARNs
variable "build_manifest_lambda_arn" {
  description = "ARN of the BuildManifest Lambda function"
  type        = string
}

variable "split_batches_lambda_arn" {
  description = "ARN of the SplitBatches Lambda function"
  type        = string
}

variable "aggregate_results_lambda_arn" {
  description = "ARN of the AggregateResults Lambda function"
  type        = string
}

variable "run_textract_lambda_arn" {
  description = "ARN of the RunTextract Lambda function"
  type        = string
}

variable "process_document_lambda_arn" {
  description = "ARN of the ProcessDocument Lambda function"
  type        = string
}

variable "super_batch_size" {
  description = "Pages per super batch for parallel processing"
  type        = number
  default     = 25
}

# Progress tracking SQS queue
variable "progress_queue_url" {
  description = "URL of the SQS FIFO queue for job progress events"
  type        = string
  default     = ""
}

variable "progress_queue_arn" {
  description = "ARN of the SQS FIFO queue for job progress events (for IAM policy)"
  type        = string
  default     = ""
}
