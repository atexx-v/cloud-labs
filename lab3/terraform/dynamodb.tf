resource "aws_dynamodb_table" "raw" {
  name         = "${var.project}-raw-measurements"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sensor_id"
  range_key    = "measured_at"

  attribute {
    name = "sensor_id"
    type = "S"
  }

  attribute {
    name = "measured_at"
    type = "S"
  }

  point_in_time_recovery {
    enabled = false
  }

  server_side_encryption {
    enabled = true
  }
}

data "aws_iam_policy_document" "processor_dynamodb" {
  statement {
    actions   = ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.raw.arn]
  }
}

resource "aws_iam_role_policy" "processor_dynamodb" {
  name   = "write-raw"
  role   = aws_iam_role.processor.id
  policy = data.aws_iam_policy_document.processor_dynamodb.json
}

data "aws_iam_policy_document" "history_dynamodb" {
  statement {
    actions   = ["dynamodb:Query"]
    resources = [aws_dynamodb_table.raw.arn]
  }
}

resource "aws_iam_role_policy" "history_dynamodb" {
  name   = "read-raw"
  role   = aws_iam_role.history.id
  policy = data.aws_iam_policy_document.history_dynamodb.json
}
