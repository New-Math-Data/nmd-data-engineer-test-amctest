output "function_arn" {
  description = "ARN of the preprocess Lambda function"
  value       = aws_lambda_function.preprocess.arn
}

output "function_name" {
  description = "Name of the preprocess Lambda function"
  value       = aws_lambda_function.preprocess.function_name
}

output "classify_report_arn" {
  description = "ARN of the ClassifyReport Lambda function"
  value       = aws_lambda_function.classify_report.arn
}

# Parallel processing Lambda outputs
output "build_manifest_arn" {
  description = "ARN of the BuildManifest Lambda function"
  value       = aws_lambda_function.build_manifest.arn
}

output "split_batches_arn" {
  description = "ARN of the SplitBatches Lambda function"
  value       = aws_lambda_function.split_batches.arn
}

output "aggregate_results_arn" {
  description = "ARN of the AggregateResults Lambda function"
  value       = aws_lambda_function.aggregate_results.arn
}

output "run_textract_arn" {
  description = "ARN of the RunTextract Lambda function"
  value       = aws_lambda_function.run_textract.arn
}

output "process_document_arn" {
  description = "ARN of the ProcessDocument Lambda function"
  value       = aws_lambda_function.process_document.arn
}

output "bluetail_layer_arn" {
  description = "ARN of the bluetail project Lambda layer"
  value       = aws_lambda_layer_version.bluetail.arn
}
