def add_tag(tag, tags=[]):
    tags.append(tag)
    return tags


def set_path(config, path, value):
    new = dict(config)          # shallow copy
    node = new
    *parents, last = path.split(".")
    for key in parents:
        node = node.setdefault(key, {})
    node[last] = value
    return new
