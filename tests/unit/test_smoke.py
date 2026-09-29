import moveeasy


def test_package_has_version():
    assert moveeasy.__version__ == "0.1.0"


def test_layers_are_importable():
    import moveeasy.application  # noqa: F401
    import moveeasy.domain  # noqa: F401
    import moveeasy.infrastructure  # noqa: F401
    import moveeasy.interfaces.api  # noqa: F401
