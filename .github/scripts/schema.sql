CREATE TABLE IF NOT EXISTS favorites (
  remote_id TEXT NOT NULL,
  device_id TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (remote_id, device_id)
);
