resource "aws_glue_catalog_database" "glue_db" {
  name = var.db_name

  tags = var.default_tags
}

