"""授权配置入口。客户包在打包时替换本模块。"""


def get_license_policy(env, bypass: str) -> tuple[bool, str, str, str, bool]:
    return (
        env.bool("LICENSE_ENABLED", default=False),
        env("LICENSE_PRODUCT_ID", default=""),
        env("LICENSE_SERVER_URL", default=""),
        env("LICENSE_PUBLIC_KEYS", default="{}"),
        bypass.lower() in {"true", "1", "yes", "on"},
    )
