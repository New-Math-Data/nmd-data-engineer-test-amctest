
resource "aws_glue_catalog_table" "table" {
  database_name = var.db_name
  name          = var.table_name

  table_type = "EXTERNAL_TABLE"

  storage_descriptor {
    location      = "s3://${var.glue_table_bucket}/${var.glue_table_path}/" # Replace with your S3 bucket
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe"
      parameters = {
        "field.delim" = ","
        "skip.header.line.count" = "1"
      }

    }

  
    dynamic "columns" {
      for_each = var.table_columns
        content {
          name = columns.value.name
          type = columns.value.type
      }
    }
  }

    

  parameters = {
    "classification" = "csv"
  }

  # tags = var.default_tags
}