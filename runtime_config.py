from pathlib import Path
from typing import Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "conf.txt"
DEFAULT_CONFIG = {
    "username": "admin",
    "password": "admin123456",
    "default_pdf": "",
}


def list_available_pdfs() -> List[Path]:
    """列出项目附近可用的 PDF 文件。"""
    candidates: List[Path] = []
    seen = set()

    for search_dir in (PROJECT_ROOT, PROJECT_ROOT.parent):
        if not search_dir.exists():
            continue
        for pattern in ("*.pdf", "*.PDF"):
            for candidate in search_dir.glob(pattern):
                resolved = candidate.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                candidates.append(candidate)

    preferred = sorted(
        candidates,
        key=lambda item: (
            0 if "题库" in item.name else 1,
            item.name.lower(),
        ),
    )
    return preferred


def _normalize_config(raw_config: Dict[str, str]) -> Dict[str, str]:
    """补齐缺失配置，并清理空白字符。"""
    config = DEFAULT_CONFIG.copy()
    for key, value in raw_config.items():
        normalized_key = str(key).strip().lower()
        if normalized_key not in config:
            continue
        config[normalized_key] = str(value).strip()
    return config


def read_runtime_config() -> Dict[str, str]:
    """读取 conf.txt 配置。"""
    if not CONFIG_PATH.exists():
        return DEFAULT_CONFIG.copy()

    raw_config: Dict[str, str] = {}
    for line in CONFIG_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        raw_config[key.strip()] = value.strip()
    return _normalize_config(raw_config)


def write_runtime_config(config: Dict[str, str]) -> None:
    """写入 conf.txt 配置。"""
    normalized = _normalize_config(config)
    content = "\n".join(
        [
            "# 题库系统本地配置",
            "# username/password: 登录账号密码",
            "# default_pdf: 默认 PDF 路径，可写相对路径或绝对路径",
            f"username={normalized['username']}",
            f"password={normalized['password']}",
            f"default_pdf={normalized['default_pdf']}",
            "",
        ]
    )
    CONFIG_PATH.write_text(content, encoding="utf-8")


def resolve_pdf_path(pdf_value: Optional[str]) -> Optional[Path]:
    """将配置中的 PDF 路径解析为真实路径。"""
    if not pdf_value:
        return None

    candidate = Path(str(pdf_value).strip())
    if not candidate.is_absolute():
        candidate = (PROJECT_ROOT / candidate).resolve()

    if candidate.exists() and candidate.is_file() and candidate.suffix.lower() == ".pdf":
        return candidate
    return None


def get_default_pdf_path(
    config: Optional[Dict[str, str]] = None,
    allow_auto_scan: bool = False,
) -> Optional[Path]:
    """优先使用 conf.txt 中的默认 PDF。"""
    runtime_config = _normalize_config(config or read_runtime_config())
    configured_pdf = resolve_pdf_path(runtime_config.get("default_pdf"))
    if configured_pdf:
        return configured_pdf

    if not allow_auto_scan:
        return None

    pdfs = list_available_pdfs()
    return pdfs[0].resolve() if pdfs else None


def ensure_runtime_config(interactive: bool = False) -> Dict[str, str]:
    """确保 conf.txt 存在；首次使用时可交互输入账号密码。"""
    if CONFIG_PATH.exists():
        config = read_runtime_config()
        write_runtime_config(config)
        return config

    config = DEFAULT_CONFIG.copy()
    default_pdf = get_default_pdf_path(config, allow_auto_scan=False)
    if default_pdf:
        try:
            config["default_pdf"] = str(default_pdf.relative_to(PROJECT_ROOT))
        except ValueError:
            config["default_pdf"] = str(default_pdf)

    if interactive:
        print("\n[INFO] 检测到首次启动，准备初始化 conf.txt")
        username = input("请输入登录用户名（默认 admin）: ").strip()
        password = input("请输入登录密码（默认 admin123456）: ").strip()

        if username:
            config["username"] = username
        if password:
            config["password"] = password

    write_runtime_config(config)
    return config
