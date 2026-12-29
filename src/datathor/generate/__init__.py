from datathor.generate.dataset import Dataset, Row

__all__ = ["Dataset", "Row", "generate"]


def __getattr__(name: str):
    # engine imports faker, which is heavy. Keep `from datathor.generate import Dataset`
    # free of that cost for the server and the UI, which never generate.
    if name == "generate":
        from datathor.generate.engine import generate

        return generate
    raise AttributeError(name)
