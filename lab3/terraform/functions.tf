locals {
  db_environment = {
    DB_HOST     = aws_db_instance.main.address
    DB_PORT     = tostring(aws_db_instance.main.port)
    DB_NAME     = var.db_name
    DB_USER     = var.db_username
    DB_PASSWORD = random_password.db.result
  }

  vpc_config = {
    subnet_ids         = aws_subnet.private[*].id
    security_group_ids = [aws_security_group.functions.id]
  }
}

data "archive_file" "processor" {
  type        = "zip"
  source_dir  = "${path.module}/../build/processor"
  output_path = "${path.module}/../build/processor.zip"
}

data "archive_file" "history" {
  type        = "zip"
  source_dir  = "${path.module}/../build/history"
  output_path = "${path.module}/../build/history.zip"
}

data "archive_file" "migrate" {
  type        = "zip"
  source_dir  = "${path.module}/../build/migrate"
  output_path = "${path.module}/../build/migrate.zip"
}

resource "aws_cloudwatch_log_group" "processor" {
  name              = "/aws/lambda/${var.project}-processor"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "history" {
  name              = "/aws/lambda/${var.project}-history"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "migrate" {
  name              = "/aws/lambda/${var.project}-migrate"
  retention_in_days = var.log_retention_days
}

resource "aws_iam_role" "processor" {
  name               = "${var.project}-processor"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role" "history" {
  name               = "${var.project}-history"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role" "migrate" {
  name               = "${var.project}-migrate"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "processor_vpc" {
  role       = aws_iam_role.processor.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy_attachment" "history_vpc" {
  role       = aws_iam_role.history.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy_attachment" "migrate_vpc" {
  role       = aws_iam_role.migrate.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

data "aws_iam_policy_document" "processor_queue" {
  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
    resources = [aws_sqs_queue.measurements.arn]
  }
}

resource "aws_iam_role_policy" "processor_queue" {
  name   = "read-from-queue"
  role   = aws_iam_role.processor.id
  policy = data.aws_iam_policy_document.processor_queue.json
}

resource "aws_lambda_function" "migrate" {
  function_name    = "${var.project}-migrate"
  role             = aws_iam_role.migrate.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "handler.handler"
  filename         = data.archive_file.migrate.output_path
  source_code_hash = data.archive_file.migrate.output_base64sha256
  timeout          = 60
  memory_size      = 256

  environment {
    variables = local.db_environment
  }

  vpc_config {
    subnet_ids         = local.vpc_config.subnet_ids
    security_group_ids = local.vpc_config.security_group_ids
  }

  depends_on = [aws_cloudwatch_log_group.migrate, aws_iam_role_policy_attachment.migrate_vpc]
}

resource "aws_lambda_invocation" "migrate" {
  function_name = aws_lambda_function.migrate.function_name
  input         = jsonencode({})

  triggers = {
    schema = filesha256("${path.module}/../functions/common/schema.sql")
    code   = data.archive_file.migrate.output_base64sha256
  }

  depends_on = [aws_db_instance.main]
}

resource "aws_lambda_function" "processor" {
  function_name    = "${var.project}-processor"
  role             = aws_iam_role.processor.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "handler.handler"
  filename         = data.archive_file.processor.output_path
  source_code_hash = data.archive_file.processor.output_base64sha256
  timeout          = var.processor_timeout
  memory_size      = 256

  environment {
    variables = merge(local.db_environment, {
      RAW_TABLE       = aws_dynamodb_table.raw.name
      IMAGES_BUCKET   = aws_s3_bucket.images.bucket
      MAX_IMAGE_BYTES = tostring(var.max_image_bytes)
    })
  }

  vpc_config {
    subnet_ids         = local.vpc_config.subnet_ids
    security_group_ids = local.vpc_config.security_group_ids
  }

  depends_on = [
    aws_cloudwatch_log_group.processor,
    aws_iam_role_policy_attachment.processor_vpc,
    aws_lambda_invocation.migrate,
  ]
}

resource "aws_lambda_event_source_mapping" "processor" {
  event_source_arn                   = aws_sqs_queue.measurements.arn
  function_name                      = aws_lambda_function.processor.arn
  batch_size                         = var.processor_batch_size
  maximum_batching_window_in_seconds = 1
  function_response_types            = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = var.processor_max_concurrency
  }

  depends_on = [aws_iam_role_policy.processor_queue]
}

resource "aws_lambda_function" "history" {
  function_name    = "${var.project}-history"
  role             = aws_iam_role.history.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "handler.handler"
  filename         = data.archive_file.history.output_path
  source_code_hash = data.archive_file.history.output_base64sha256
  timeout          = 15
  memory_size      = 256

  environment {
    variables = merge(local.db_environment, {
      API_KEY       = random_password.api_key.result
      DEFAULT_LIMIT = tostring(var.history_default_limit)
      MAX_LIMIT     = tostring(var.history_max_limit)
      RAW_TABLE     = aws_dynamodb_table.raw.name
      IMAGES_BUCKET = aws_s3_bucket.images.bucket
      IMAGE_URL_TTL = tostring(var.image_url_ttl)
    })
  }

  vpc_config {
    subnet_ids         = local.vpc_config.subnet_ids
    security_group_ids = local.vpc_config.security_group_ids
  }

  depends_on = [
    aws_cloudwatch_log_group.history,
    aws_iam_role_policy_attachment.history_vpc,
    aws_lambda_invocation.migrate,
  ]
}

resource "aws_apigatewayv2_integration" "history" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.history.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "history" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /sensors/{sensor_id}/history"
  target    = "integrations/${aws_apigatewayv2_integration.history.id}"
}

resource "aws_lambda_permission" "history" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.history.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}
