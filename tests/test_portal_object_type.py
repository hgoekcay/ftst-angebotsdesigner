from website_portal import project_object_type


def test_project_object_type():
    industrial = {"project_summary": "Objektart: Industrieobjekt"}
    assert project_object_type(industrial, "auto") == "industrial"
    assert project_object_type(industrial, "commercial") == "commercial"
    assert project_object_type(industrial, "unknown") == "unknown"
    assert project_object_type(dict(industrial, customer_title="Gewerbeobjekt"), "auto") == "unknown"
    assert project_object_type({"client": {"company": "Industrieobjekt GmbH"}}, "auto") == "unknown"
