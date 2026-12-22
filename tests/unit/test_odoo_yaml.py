import pytest
from pathlib import Path
from bv.intake.odoo_yaml import load_odoo_yaml, create_odoo_template
from bv.core.errors import IntakeError

def test_load_odoo_yaml(tmp_path):
    yaml_file = tmp_path / "odoo.yaml"
    yaml_file.write_text("""
full_name: "Test Agency LLC"
trade_license_no: "123456"
trade_license_expiry: "31/12/2025"
""", encoding="utf-8")
    
    agency = load_odoo_yaml(yaml_file)
    assert agency.full_name == "Test Agency LLC"
    assert agency.trade_license_no == "123456"
    assert str(agency.trade_license_expiry) == "2025-12-31"

def test_load_odoo_yaml_missing_file(tmp_path):
    with pytest.raises(IntakeError, match="not found"):
        load_odoo_yaml(tmp_path / "nonexistent.yaml")

def test_load_odoo_yaml_invalid_yaml(tmp_path):
    yaml_file = tmp_path / "odoo.yaml"
    yaml_file.write_text("not: a: valid: yaml: [", encoding="utf-8")
    
    with pytest.raises(IntakeError):
        load_odoo_yaml(yaml_file)

def test_load_odoo_yaml_not_mapping(tmp_path):
    yaml_file = tmp_path / "odoo.yaml"
    yaml_file.write_text("- item1\n- item2", encoding="utf-8")
    
    with pytest.raises(IntakeError, match="must be a mapping"):
        load_odoo_yaml(yaml_file)

def test_load_odoo_yaml_validation_error(tmp_path):
    yaml_file = tmp_path / "odoo.yaml"
    yaml_file.write_text("trade_license_expiry: not-a-date", encoding="utf-8")
    
    with pytest.raises(IntakeError, match="Invalid Odoo YAML"):
        load_odoo_yaml(yaml_file)

def test_create_odoo_template(tmp_path):
    template_file = tmp_path / "odoo.yaml.template"
    create_odoo_template(template_file)
    
    content = template_file.read_text(encoding="utf-8")
    assert "full_name:" in content
    assert "trade_license_no:" in content
    assert "iban:" in content
    assert "DD/MM/YYYY" in content
