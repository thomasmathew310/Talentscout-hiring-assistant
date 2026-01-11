from utils import (
    valid_email,
    valid_phone,
    parse_experience,
    contains_exit_keyword,
    normalize_tech_stack,
    coerce_json,
)

def test_email():
    assert valid_email("a@b.com")
    assert not valid_email("murali@")
    assert not valid_email("noatsymbol.com")

def test_phone():
    assert valid_phone("9876543210")
    assert valid_phone("+91 98765 43210")
    assert not valid_phone("123")

def test_experience():
    assert parse_experience("2") == 2.0
    assert parse_experience("1.5") == 1.5
    assert parse_experience("two years") is None

def test_exit_keyword():
    assert contains_exit_keyword("bye")
    assert contains_exit_keyword("ok bye bro")
    assert contains_exit_keyword("please stop now")
    assert not contains_exit_keyword("good morning")

def test_stack_normalization():
    norm = normalize_tech_stack("MERN, AWS, Docker, Kafka, Java")
    items = [x.lower() for x in norm["items"]]
    # MERN expansion
    assert "mongodb" in items
    assert "express" in items
    assert "react" in items
    assert "node.js" in items
    assert "aws" in items
    assert "docker" in items
    assert "kafka" in items
    assert "java" in items

def test_coerce_json():
    data = coerce_json('{"questions":[{"tech":"Java","difficulty":"easy","question":"X?"}]}')
    assert "questions" in data
    # extra text around JSON
    data2 = coerce_json('here you go {"questions": []} thanks')
    assert "questions" in data2
