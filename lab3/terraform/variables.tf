variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "project" {
  type    = string
  default = "iot-pipeline"
}

variable "log_retention_days" {
  type    = number
  default = 3
}

variable "ingest_timeout" {
  type    = number
  default = 10
}

variable "processor_timeout" {
  type    = number
  default = 10
}

variable "queue_visibility_timeout" {
  type    = number
  default = 60
}

variable "max_receive_count" {
  type    = number
  default = 3
}

variable "processor_batch_size" {
  type    = number
  default = 10
}

variable "processor_max_concurrency" {
  type    = number
  default = 5
}

variable "history_default_limit" {
  type    = number
  default = 100
}

variable "history_max_limit" {
  type    = number
  default = 1000
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_name" {
  type    = string
  default = "iot"
}

variable "db_username" {
  type    = string
  default = "iot_admin"
}

variable "upload_url_ttl" {
  type    = number
  default = 300
}

variable "image_url_ttl" {
  type    = number
  default = 600
}

variable "max_image_bytes" {
  type    = number
  default = 1048576
}
