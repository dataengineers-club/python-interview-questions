import copy


def add_tag(tag, tags=None) -> list:
    """Return tags with tag appended; None starts a new list."""
    if tags is None:
        tags = []
    tags.append(tag)
    return tags


def set_path(config, path, value) -> dict:
    """Return a new config with value set at the dotted path."""
    parts = path.split(".")
    new = copy.deepcopy(config)
    node = new
    for key in parts[:-1]:
        node = node.setdefault(key, {})
    node[parts[-1]] = copy.deepcopy(value)
    return new


if __name__ == "__main__":
    add_tag("a")
    print("add_tag:", add_tag("b"))
    base = {"db": {"pool": {"size": 5}}}
    new = set_path(base, "db.pool.size", 10)
    print("base:", base)
    print("new: ", new)
