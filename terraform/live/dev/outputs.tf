output "s3_bucket_name" {
  description = "Primary pipeline S3 bucket"
  value       = module.s3.bucket_name
}

output "state_machine_arn" {
  description = "Step Functions state machine ARN"
  value       = module.step_functions.state_machine_arn
}

output "state_machine_name" {
  description = "Step Functions state machine name"
  value       = module.step_functions.state_machine_name
}

output "progress_queue_url" {
  description = "SQS FIFO queue URL for job progress events"
  value       = module.sqs.queue_url
}

output "textract_cache_table" {
  description = "DynamoDB table name for Textract cache"
  value       = module.dynamodb.table_name
}

output "eventbridge_rule" {
  description = "EventBridge rule name for S3 upload triggers"
  value       = module.eventbridge.rule_name
}
