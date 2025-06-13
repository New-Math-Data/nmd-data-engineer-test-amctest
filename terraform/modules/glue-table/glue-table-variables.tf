variable "db_name" {
    type = string
}

variable "table_name" {
    type = string
}

variable glue_table_bucket {
    type = string
}

variable glue_table_path {
    type = string
}

variable "table_columns" {
  description = "List of column definitions for the orders table"
  type = list(object({
    name = string
    type = string
  }))
}

variable "default_tags" {
  type = map(string)
  description = "Default tags to apply to all resources"
}