package main

import rego.v1

# Resources that will exist after this change
planned contains r if {
	some r in input.resource_changes
	r.mode == "managed"
	r.change.after != null
}

taggable(r) if "tags" in object.keys(r.change.after)

has_tag(r, name) if r.change.after.tags_all[name] != ""

has_tag(r, name) if r.change.after.tags[name] != ""

# Rule 1: mandatory tags
deny contains {"msg": msg, "rule": "ORG_REQUIRED_TAG", "resource": r.address} if {
	some r in planned
	taggable(r)
	some name in data.company.required_tags
	not has_tag(r, name)
	msg := sprintf("Required tag '%s' is missing", [name])
}

# Rule 2: databases must be encrypted
deny contains {"msg": "Database storage is not encrypted", "rule": "CKV_AWS_16", "resource": r.address} if {
	some r in planned
	r.type in {"aws_db_instance", "aws_rds_cluster"}
	not is_string(r.change.after.replicate_source_db) # replicas inherit encryption
	not r.change.after.storage_encrypted == true
}

# Rule 3: approved regions only
region(p) := p.expressions.region.constant_value

region(p) := input.variables[name].value if {
	some ref in p.expressions.region.references
	startswith(ref, "var.")
	name := substring(ref, 4, -1)
}

deny contains {"msg": msg, "rule": "ORG_REGION", "resource": key} if {
	some key, p in input.configuration.provider_config
	p.name == "aws"
	not region_allowed(p)
	msg := sprintf("Region is missing or not approved. Allowed: %s", [concat(", ", data.company.allowed_regions)])
}

region_allowed(p) if region(p) in data.company.allowed_regions

# Rule 4: SSH must not be open to the world
world := {"0.0.0.0/0", "::/0"}

covers_ssh(rule) if rule.protocol == "-1"

covers_ssh(rule) if rule.ip_protocol == "-1"

covers_ssh(rule) if {
	rule.from_port <= 22
	rule.to_port >= 22
}

open_to_world(rule) if {
	some cidr in rule.cidr_blocks
	cidr in world
}

open_to_world(rule) if {
	some cidr in rule.ipv6_cidr_blocks
	cidr in world
}

open_to_world(rule) if rule.cidr_ipv4 in world

open_to_world(rule) if rule.cidr_ipv6 in world

ingress_rules(r) := r.change.after.ingress if r.type == "aws_security_group"

ingress_rules(r) := [r.change.after] if {
	r.type == "aws_security_group_rule"
	r.change.after.type == "ingress"
}

ingress_rules(r) := [r.change.after] if r.type == "aws_vpc_security_group_ingress_rule"

deny contains {"msg": "SSH is open to the internet", "rule": "CKV_AWS_24", "resource": r.address} if {
	some r in planned
	some rule in ingress_rules(r)
	covers_ssh(rule)
	open_to_world(rule)
}
