-- PostgreSQL schema for the Rockfall Phase 1 prototype (generated from the SQLAlchemy models; also created automatically at API start-up).
-- psql usage:  createdb rockfall_db ; psql -d rockfall_db -f database/schema.sql
-- Tables: monitoring_zones, uploaded_images, detection_results, weather_observations, terrain_observations, risk_predictions, alerts, reports

CREATE TABLE monitoring_zones (
	zone_id VARCHAR(16) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	geometry_geojson JSONB NOT NULL, 
	centroid_lat FLOAT NOT NULL, 
	centroid_lon FLOAT NOT NULL, 
	elevation_mean_m FLOAT, 
	slope_mean_deg FLOAT, 
	is_illustrative BOOLEAN NOT NULL, 
	selection_basis VARCHAR(64), 
	notes TEXT, 
	last_updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (zone_id)
);


CREATE TABLE reports (
	id SERIAL NOT NULL, 
	report_code VARCHAR(24) NOT NULL, 
	report_type VARCHAR(24) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	parameters JSONB NOT NULL, 
	content JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_report_type CHECK (report_type in ('detection','zone_risk','weather_summary','alert_history','model_evaluation')), 
	UNIQUE (report_code)
);

CREATE INDEX ix_reports_created_at ON reports (created_at);
CREATE INDEX ix_reports_report_type ON reports (report_type);

CREATE TABLE terrain_observations (
	id SERIAL NOT NULL, 
	zone_id VARCHAR(16) NOT NULL, 
	source VARCHAR(64) NOT NULL, 
	elevation_mean_m FLOAT, 
	elevation_min_m FLOAT, 
	elevation_max_m FLOAT, 
	relief_m FLOAT, 
	slope_mean_deg FLOAT, 
	slope_p90_deg FLOAT, 
	slope_max_deg FLOAT, 
	aspect_circular_mean_deg FLOAT, 
	n_pixels INTEGER, 
	computed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_terrain_zone_source UNIQUE (zone_id, source), 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE CASCADE
);

CREATE INDEX ix_terrain_observations_zone_id ON terrain_observations (zone_id);

CREATE TABLE uploaded_images (
	id SERIAL NOT NULL, 
	zone_id VARCHAR(16), 
	original_filename VARCHAR(255) NOT NULL, 
	stored_filename VARCHAR(64) NOT NULL, 
	content_type VARCHAR(32) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE SET NULL, 
	UNIQUE (stored_filename)
);

CREATE INDEX ix_uploaded_images_sha256 ON uploaded_images (sha256);
CREATE INDEX ix_uploaded_images_zone_id ON uploaded_images (zone_id);

CREATE TABLE weather_observations (
	id SERIAL NOT NULL, 
	zone_id VARCHAR(16) NOT NULL, 
	latitude FLOAT NOT NULL, 
	longitude FLOAT NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	data_type VARCHAR(12) NOT NULL, 
	temperature_c FLOAT, 
	relative_humidity_pct FLOAT, 
	wind_speed_kmh FLOAT, 
	precipitation_mm FLOAT, 
	source VARCHAR(64) NOT NULL, 
	retrieved_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_weather_zone_time_type UNIQUE (zone_id, observed_at, data_type), 
	CONSTRAINT ck_weather_data_type CHECK (data_type in ('historical','current','forecast')), 
	CONSTRAINT ck_weather_rh CHECK (relative_humidity_pct is null or (relative_humidity_pct >= 0 and relative_humidity_pct <= 100)), 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE CASCADE
);

CREATE INDEX ix_weather_zone_time ON weather_observations (zone_id, observed_at);

CREATE TABLE detection_results (
	id SERIAL NOT NULL, 
	image_id INTEGER NOT NULL, 
	zone_id VARCHAR(16), 
	model_name VARCHAR(64) NOT NULL, 
	conf_threshold FLOAT NOT NULL, 
	crack_count INTEGER NOT NULL, 
	loose_rock_count INTEGER NOT NULL, 
	rockfall_count INTEGER NOT NULL, 
	avg_confidence FLOAT NOT NULL, 
	detections JSONB NOT NULL, 
	inference_ms FLOAT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_det_counts CHECK (crack_count >= 0 and loose_rock_count >= 0 and rockfall_count >= 0), 
	FOREIGN KEY(image_id) REFERENCES uploaded_images (id) ON DELETE CASCADE, 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE SET NULL
);

CREATE INDEX ix_det_zone_time ON detection_results (zone_id, created_at);
CREATE INDEX ix_detection_results_image_id ON detection_results (image_id);

CREATE TABLE risk_predictions (
	id SERIAL NOT NULL, 
	zone_id VARCHAR(16) NOT NULL, 
	detection_id INTEGER, 
	input_source VARCHAR(12) NOT NULL, 
	weather_feature_time TIMESTAMP WITH TIME ZONE, 
	features JSONB NOT NULL, 
	risk_level INTEGER NOT NULL, 
	risk_class VARCHAR(10) NOT NULL, 
	probabilities JSONB NOT NULL, 
	top_factors JSONB NOT NULL, 
	out_of_range JSONB NOT NULL, 
	model_file VARCHAR(128) NOT NULL, 
	model_status TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_risk_level CHECK (risk_level in (0,1,2)), 
	CONSTRAINT ck_risk_source CHECK (input_source in ('pipeline','manual')), 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE CASCADE, 
	FOREIGN KEY(detection_id) REFERENCES detection_results (id) ON DELETE SET NULL
);

CREATE INDEX ix_risk_zone_time ON risk_predictions (zone_id, created_at);

CREATE TABLE alerts (
	id SERIAL NOT NULL, 
	alert_code VARCHAR(24) NOT NULL, 
	zone_id VARCHAR(16) NOT NULL, 
	risk_prediction_id INTEGER, 
	risk_level VARCHAR(10) NOT NULL, 
	status VARCHAR(14) NOT NULL, 
	evidence JSONB NOT NULL, 
	occurrences INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	acknowledged_at TIMESTAMP WITH TIME ZONE, 
	resolved_at TIMESTAMP WITH TIME ZONE, 
	note TEXT, 
	disclaimer TEXT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_alert_level CHECK (risk_level in ('Low','Moderate','High')), 
	CONSTRAINT ck_alert_status CHECK (status in ('open','acknowledged','resolved')), 
	UNIQUE (alert_code), 
	FOREIGN KEY(zone_id) REFERENCES monitoring_zones (zone_id) ON DELETE CASCADE, 
	FOREIGN KEY(risk_prediction_id) REFERENCES risk_predictions (id) ON DELETE SET NULL
);

CREATE INDEX ix_alert_zone_status ON alerts (zone_id, status);
CREATE INDEX ix_alerts_created_at ON alerts (created_at);
