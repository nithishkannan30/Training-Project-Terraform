import pytest

import ai
import verify

ORIGINAL = 'resource "aws_db_instance" "app" {\n  password          = "hunter2-secret"\n  storage_encrypted = false\n}'


def test_secrets_are_hidden_before_leaving():
    assert "hunter2-secret" not in ai.redact(ORIGINAL)
    assert "AKIAABCDEFGHIJKLMNOP" not in ai.redact('x = "AKIAABCDEFGHIJKLMNOP"')


def test_variables_are_not_treated_as_secrets():
    assert ai.redact("password = var.db_password") == "password = var.db_password"


def test_secret_is_restored_for_checking():
    assert verify.restore_secrets(ai.redact(ORIGINAL), ORIGINAL) == ORIGINAL


def test_second_block_is_rejected():
    assert not verify.is_one_block(ORIGINAL + '\nresource "aws_s3_bucket" "x" {\n}', ORIGINAL)


@pytest.mark.parametrize("cheat", ["#checkov:skip=CKV_AWS_16", "#trivy:ignore:AWS-0080", 'provisioner "local-exec" {}'])
def test_cheating_fixes_are_caught(cheat):
    assert verify.FORBIDDEN.search(cheat)


def test_block_is_found_in_the_right_file(tmp_path):
    (tmp_path / "main.tf").write_text(ORIGINAL + "\n")
    assert ai.find_block(tmp_path, ".", "aws_db_instance.app") == ("main.tf", ORIGINAL)
