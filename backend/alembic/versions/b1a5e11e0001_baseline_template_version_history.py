"""baseline: template version history (frozen DDL)

Revision ID: b1a5e11e0001
Revises:
Create Date: 2026-12-05

Squashed baseline reflecting the CycleTemplateVersion schema.
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'b1a5e11e0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""CREATE TYPE role AS ENUM ('operator', 'maintenance', 'director', 'admin')""")
    op.execute("""CREATE TYPE personstatus AS ENUM ('active', 'disabled')""")
    op.execute("""CREATE TYPE shiftdefstatus AS ENUM ('active', 'disabled')""")
    op.execute("""CREATE TYPE dutystatus AS ENUM ('scheduled', 'leave_pending', 'covered', 'conflict')""")
    op.execute("""CREATE TYPE dutymark AS ENUM ('none', 'swap', 'cover', 'substitute')""")
    op.execute("""CREATE TYPE leavestatus AS ENUM ('pending', 'awaiting_coverage', 'approved', 'rejected', 'withdrawn', 'voided')""")
    op.execute("""CREATE TYPE coveragestatus AS ENUM ('pending', 'effective', 'rejected', 'revoked')""")
    op.execute("""CREATE TYPE swapstatus AS ENUM ('pending', 'effective', 'rejected', 'director_rejected', 'cancelled')""")
    op.execute("""CREATE TYPE substitutestatus AS ENUM ('pending', 'effective', 'rejected', 'cancelled')""")
    op.execute("""CREATE TYPE logconclusion AS ENUM ('normal', 'abnormal')""")
    op.execute("""CREATE TABLE coverages (
	id SERIAL NOT NULL, 
	leave_request_id INTEGER NOT NULL, 
	duty_shift_id INTEGER NOT NULL, 
	assignee_id INTEGER NOT NULL, 
	assigned_by INTEGER NOT NULL, 
	forced BOOLEAN NOT NULL, 
	status coveragestatus NOT NULL, 
	confirmed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE cycle_template_versions (
	id SERIAL NOT NULL, 
	template_id INTEGER NOT NULL, 
	version_number INTEGER NOT NULL, 
	parent_version_id INTEGER, 
	effective_from DATE NOT NULL, 
	cycle_days INTEGER NOT NULL, 
	is_draft BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_version_template_number UNIQUE (template_id, version_number)
)""")
    op.execute("""CREATE TABLE cycle_templates (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	description VARCHAR(200), 
	current_version_id INTEGER, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_template_room UNIQUE (room_id)
)""")
    op.execute("""CREATE TABLE duty_shifts (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	duty_date DATE NOT NULL, 
	shift_def_id INTEGER NOT NULL, 
	slot_index INTEGER NOT NULL, 
	shift_name VARCHAR(50) NOT NULL, 
	start_time TIME WITHOUT TIME ZONE NOT NULL, 
	end_time TIME WITHOUT TIME ZONE NOT NULL, 
	required_count INTEGER NOT NULL, 
	color VARCHAR(20) NOT NULL, 
	template_id INTEGER, 
	template_version_id INTEGER, 
	original_person_id INTEGER NOT NULL, 
	actual_person_id INTEGER NOT NULL, 
	status dutystatus NOT NULL, 
	mark dutymark NOT NULL, 
	leave_request_id INTEGER, 
	coverage_id INTEGER, 
	swap_request_id INTEGER, 
	substitute_request_id INTEGER, 
	conflict_reason VARCHAR(200), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_duty_slot UNIQUE (room_id, duty_date, shift_def_id, slot_index)
)""")
    op.execute("""CREATE TABLE holidays (
	id SERIAL NOT NULL, 
	holiday_date DATE NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	type VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (holiday_date), 
	UNIQUE (holiday_date)
)""")
    op.execute("""CREATE TABLE stations (
	id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name), 
	UNIQUE (name)
)""")
    op.execute("""CREATE TABLE substitute_requests (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	requester_id INTEGER NOT NULL, 
	substitute_id INTEGER NOT NULL, 
	duty_shift_id INTEGER NOT NULL, 
	status substitutestatus NOT NULL, 
	confirmed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE rooms (
	id SERIAL NOT NULL, 
	station_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE persons (
	id SERIAL NOT NULL, 
	room_id INTEGER, 
	name VARCHAR(50) NOT NULL, 
	employee_no VARCHAR(50), 
	role role NOT NULL, 
	phone VARCHAR(30), 
	status personstatus NOT NULL, 
	username VARCHAR(50), 
	password_hash VARCHAR(200), 
	openid VARCHAR(100), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username), 
	UNIQUE (openid), 
	UNIQUE (username), 
	UNIQUE (openid)
)""")
    op.execute("""CREATE TABLE shift_definitions (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	start_time TIME WITHOUT TIME ZONE NOT NULL, 
	end_time TIME WITHOUT TIME ZONE NOT NULL, 
	required_count INTEGER NOT NULL, 
	color VARCHAR(20) NOT NULL, 
	status shiftdefstatus NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	room_id INTEGER, 
	actor_id INTEGER NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	target_type VARCHAR(40), 
	target_id INTEGER, 
	detail JSON, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE cycle_template_slots (
	id SERIAL NOT NULL, 
	version_id INTEGER NOT NULL, 
	shift_def_id INTEGER NOT NULL, 
	sequence_index INTEGER NOT NULL, 
	person_index INTEGER NOT NULL, 
	person_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tpl_shift_seq_person UNIQUE (version_id, shift_def_id, sequence_index, person_index)
)""")
    op.execute("""CREATE TABLE duty_logs (
	id SERIAL NOT NULL, 
	duty_shift_id INTEGER NOT NULL, 
	room_id INTEGER NOT NULL, 
	author_id INTEGER NOT NULL, 
	conclusion logconclusion NOT NULL, 
	equipment_status TEXT, 
	issues_handling TEXT, 
	handover TEXT, 
	remark TEXT, 
	has_broadcast_incident BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (duty_shift_id), 
	UNIQUE (duty_shift_id)
)""")
    op.execute("""CREATE TABLE leave_requests (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	person_id INTEGER NOT NULL, 
	leave_type VARCHAR(30) NOT NULL, 
	reason TEXT NOT NULL, 
	date_from DATE NOT NULL, 
	date_to DATE NOT NULL, 
	status leavestatus NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE messages (
	id SERIAL NOT NULL, 
	person_id INTEGER NOT NULL, 
	type VARCHAR(40) NOT NULL, 
	title VARCHAR(100) NOT NULL, 
	content TEXT NOT NULL, 
	ref_type VARCHAR(40), 
	ref_id INTEGER, 
	is_read BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE miniapp_bind_codes (
	id SERIAL NOT NULL, 
	person_id INTEGER NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	used BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE swap_requests (
	id SERIAL NOT NULL, 
	room_id INTEGER NOT NULL, 
	initiator_id INTEGER NOT NULL, 
	target_id INTEGER NOT NULL, 
	status swapstatus NOT NULL, 
	confirmed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE leave_request_items (
	id SERIAL NOT NULL, 
	leave_request_id INTEGER NOT NULL, 
	duty_shift_id INTEGER NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE swap_items (
	id SERIAL NOT NULL, 
	swap_request_id INTEGER NOT NULL, 
	initiator_shift_id INTEGER NOT NULL, 
	target_shift_id INTEGER NOT NULL, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE INDEX ix_coverages_leave_request_id ON coverages (leave_request_id)""")
    op.execute("""CREATE INDEX ix_duty_shifts_room_id ON duty_shifts (room_id)""")
    op.execute("""CREATE INDEX ix_duty_shifts_duty_date ON duty_shifts (duty_date)""")
    op.execute("""CREATE INDEX ix_audit_logs_action ON audit_logs (action)""")
    op.execute("""CREATE INDEX ix_messages_person_id ON messages (person_id)""")
    op.execute("""CREATE INDEX ix_miniapp_bind_codes_code ON miniapp_bind_codes (code)""")
    op.execute("""CREATE INDEX ix_miniapp_bind_codes_person_id ON miniapp_bind_codes (person_id)""")
    op.execute("""CREATE INDEX ix_leave_request_items_leave_request_id ON leave_request_items (leave_request_id)""")
    op.execute("""CREATE INDEX ix_swap_items_swap_request_id ON swap_items (swap_request_id)""")
    op.execute("""ALTER TABLE coverages ADD FOREIGN KEY(leave_request_id) REFERENCES leave_requests (id)""")
    op.execute("""ALTER TABLE coverages ADD FOREIGN KEY(duty_shift_id) REFERENCES duty_shifts (id)""")
    op.execute("""ALTER TABLE coverages ADD FOREIGN KEY(assignee_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE coverages ADD FOREIGN KEY(assigned_by) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE cycle_template_versions ADD FOREIGN KEY(created_by) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE cycle_template_versions ADD FOREIGN KEY(template_id) REFERENCES cycle_templates (id)""")
    op.execute("""ALTER TABLE cycle_template_versions ADD CONSTRAINT fk_version_parent FOREIGN KEY(parent_version_id) REFERENCES cycle_template_versions (id)""")
    op.execute("""ALTER TABLE cycle_templates ADD FOREIGN KEY(created_by) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE cycle_templates ADD CONSTRAINT fk_template_current_version FOREIGN KEY(current_version_id) REFERENCES cycle_template_versions (id)""")
    op.execute("""ALTER TABLE cycle_templates ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(shift_def_id) REFERENCES shift_definitions (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(leave_request_id) REFERENCES leave_requests (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD CONSTRAINT fk_duty_shifts_template_version_id FOREIGN KEY(template_version_id) REFERENCES cycle_template_versions (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(actual_person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD CONSTRAINT fk_duty_shifts_coverage_id FOREIGN KEY(coverage_id) REFERENCES coverages (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD CONSTRAINT fk_duty_shifts_substitute_request_id FOREIGN KEY(substitute_request_id) REFERENCES substitute_requests (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(template_id) REFERENCES cycle_templates (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(swap_request_id) REFERENCES swap_requests (id)""")
    op.execute("""ALTER TABLE duty_shifts ADD FOREIGN KEY(original_person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE substitute_requests ADD FOREIGN KEY(duty_shift_id) REFERENCES duty_shifts (id)""")
    op.execute("""ALTER TABLE substitute_requests ADD FOREIGN KEY(requester_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE substitute_requests ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE substitute_requests ADD FOREIGN KEY(substitute_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE rooms ADD FOREIGN KEY(station_id) REFERENCES stations (id)""")
    op.execute("""ALTER TABLE persons ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE shift_definitions ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE audit_logs ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE audit_logs ADD FOREIGN KEY(actor_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE cycle_template_slots ADD FOREIGN KEY(shift_def_id) REFERENCES shift_definitions (id)""")
    op.execute("""ALTER TABLE cycle_template_slots ADD FOREIGN KEY(version_id) REFERENCES cycle_template_versions (id)""")
    op.execute("""ALTER TABLE cycle_template_slots ADD FOREIGN KEY(person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE duty_logs ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE duty_logs ADD FOREIGN KEY(author_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE duty_logs ADD FOREIGN KEY(duty_shift_id) REFERENCES duty_shifts (id)""")
    op.execute("""ALTER TABLE leave_requests ADD FOREIGN KEY(person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE leave_requests ADD FOREIGN KEY(approved_by) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE leave_requests ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE messages ADD FOREIGN KEY(person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE miniapp_bind_codes ADD FOREIGN KEY(person_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE swap_requests ADD FOREIGN KEY(room_id) REFERENCES rooms (id)""")
    op.execute("""ALTER TABLE swap_requests ADD FOREIGN KEY(target_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE swap_requests ADD FOREIGN KEY(initiator_id) REFERENCES persons (id)""")
    op.execute("""ALTER TABLE leave_request_items ADD FOREIGN KEY(duty_shift_id) REFERENCES duty_shifts (id)""")
    op.execute("""ALTER TABLE leave_request_items ADD FOREIGN KEY(leave_request_id) REFERENCES leave_requests (id)""")
    op.execute("""ALTER TABLE swap_items ADD FOREIGN KEY(initiator_shift_id) REFERENCES duty_shifts (id)""")
    op.execute("""ALTER TABLE swap_items ADD FOREIGN KEY(swap_request_id) REFERENCES swap_requests (id)""")
    op.execute("""ALTER TABLE swap_items ADD FOREIGN KEY(target_shift_id) REFERENCES duty_shifts (id)""")


def downgrade() -> None:
    op.execute("""DROP TABLE IF EXISTS swap_items CASCADE""")
    op.execute("""DROP TABLE IF EXISTS leave_request_items CASCADE""")
    op.execute("""DROP TABLE IF EXISTS swap_requests CASCADE""")
    op.execute("""DROP TABLE IF EXISTS miniapp_bind_codes CASCADE""")
    op.execute("""DROP TABLE IF EXISTS messages CASCADE""")
    op.execute("""DROP TABLE IF EXISTS leave_requests CASCADE""")
    op.execute("""DROP TABLE IF EXISTS duty_logs CASCADE""")
    op.execute("""DROP TABLE IF EXISTS cycle_template_slots CASCADE""")
    op.execute("""DROP TABLE IF EXISTS audit_logs CASCADE""")
    op.execute("""DROP TABLE IF EXISTS shift_definitions CASCADE""")
    op.execute("""DROP TABLE IF EXISTS persons CASCADE""")
    op.execute("""DROP TABLE IF EXISTS rooms CASCADE""")
    op.execute("""DROP TABLE IF EXISTS substitute_requests CASCADE""")
    op.execute("""DROP TABLE IF EXISTS stations CASCADE""")
    op.execute("""DROP TABLE IF EXISTS holidays CASCADE""")
    op.execute("""DROP TABLE IF EXISTS duty_shifts CASCADE""")
    op.execute("""DROP TABLE IF EXISTS cycle_templates CASCADE""")
    op.execute("""DROP TABLE IF EXISTS cycle_template_versions CASCADE""")
    op.execute("""DROP TABLE IF EXISTS coverages CASCADE""")
    op.execute("""DROP TYPE IF EXISTS role""")
    op.execute("""DROP TYPE IF EXISTS personstatus""")
    op.execute("""DROP TYPE IF EXISTS shiftdefstatus""")
    op.execute("""DROP TYPE IF EXISTS dutystatus""")
    op.execute("""DROP TYPE IF EXISTS dutymark""")
    op.execute("""DROP TYPE IF EXISTS leavestatus""")
    op.execute("""DROP TYPE IF EXISTS coveragestatus""")
    op.execute("""DROP TYPE IF EXISTS swapstatus""")
    op.execute("""DROP TYPE IF EXISTS substitutestatus""")
    op.execute("""DROP TYPE IF EXISTS logconclusion""")

