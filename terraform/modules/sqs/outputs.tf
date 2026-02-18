output "queue_url" {
  description = "URL of the job progress FIFO queue"
  value       = aws_sqs_queue.progress.url
}

output "queue_arn" {
  description = "ARN of the job progress FIFO queue"
  value       = aws_sqs_queue.progress.arn
}

output "dlq_url" {
  description = "URL of the job progress dead-letter queue"
  value       = aws_sqs_queue.progress_dlq.url
}

output "dlq_arn" {
  description = "ARN of the job progress dead-letter queue"
  value       = aws_sqs_queue.progress_dlq.arn
}
