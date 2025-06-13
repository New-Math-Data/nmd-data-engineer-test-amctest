resource "aws_s3_bucket" "data" {
  bucket = "${var.app_name}-bucket"

  tags = merge({
        Name        = "${var.app_name}-bucket"
        Environment = "${var.env}"
    }, var.default_tags
  )
  
  force_destroy = true

}
