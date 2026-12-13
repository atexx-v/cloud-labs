CREATE TABLE IF NOT EXISTS measurements (
    sensor_id      text             NOT NULL,
    measured_at    timestamptz      NOT NULL,
    sensor_type    text             NOT NULL,
    raw_value      double precision NOT NULL,
    raw_unit       text             NOT NULL,
    value          double precision NOT NULL,
    unit           text             NOT NULL,
    lat            double precision NOT NULL,
    lon            double precision NOT NULL,
    delta          double precision,
    is_anomaly     boolean          NOT NULL DEFAULT false,
    anomaly_reason text,
    object_key     text,
    message_id     text             NOT NULL,
    received_at    timestamptz      NOT NULL,
    processed_at   timestamptz      NOT NULL DEFAULT now(),
    PRIMARY KEY (sensor_id, measured_at)
);

CREATE INDEX IF NOT EXISTS measurements_type_time_idx ON measurements (sensor_type, measured_at DESC);
