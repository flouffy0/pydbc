from pyprove import ensures, requires


@requires("flag")
@ensures("result == flag")
def identity_bool(flag: bool) -> bool:
    return flag
