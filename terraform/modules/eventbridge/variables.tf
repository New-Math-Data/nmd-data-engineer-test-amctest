variable "name" {
  description = "Name prefix for EventBridge resources"
  type        = string
}

variable "source_bucket_name" {
  description = "Name of the S3 bucket to watch for uploads"
  type        = string
}

variable "source_bucket_arn" {
  description = "ARN of the S3 bucket to watch for uploads"
  type        = string
}

variable "input_prefix" {
  description = "S3 prefix to watch for uploads (e.g., 'input/')"
  type        = string
  default     = "input"
}

variable "state_machine_arn" {
  description = "ARN of the Step Functions state machine to trigger"
  type        = string
}
