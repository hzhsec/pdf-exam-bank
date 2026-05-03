# -*- coding: utf-8 -*-
"""
题库系统主启动脚本
用于快速启动 PDF 解析和后端服务
"""

import os
import sys
import shutil
import subprocess
import time
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent
PARSER_DIR = PROJECT_ROOT / "parser"
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
FRONTEND_NODE_MODULES = FRONTEND_DIR / "node_modules"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from runtime_config import ensure_runtime_config, get_default_pdf_path, write_runtime_config  # noqa: E402


DEFAULT_PDF = get_default_pdf_path()


def build_backend_command():
    """构建后端启动命令。"""
    return [sys.executable, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]


def get_npm_executable():
    """在 Windows 上优先使用 npm.cmd，避免子进程找不到 npm。"""
    if os.name == "nt":
        npm_cmd = shutil.which("npm.cmd")
        if npm_cmd:
            return npm_cmd

    npm_bin = shutil.which("npm")
    if npm_bin:
        return npm_bin

    raise FileNotFoundError("未找到 npm 或 npm.cmd")


def build_frontend_command():
    """构建前端启动命令。"""
    return [get_npm_executable(), "run", "dev"]


def build_frontend_install_command():
    """构建前端依赖安装命令。"""
    return [get_npm_executable(), "install"]


def ensure_frontend_dependencies():
    """确保前端依赖已安装。"""
    if FRONTEND_NODE_MODULES.exists():
        return True

    print("\n[INFO] 检测到前端依赖缺失，正在安装...")
    try:
        subprocess.run(build_frontend_install_command(), cwd=FRONTEND_DIR, check=True)
        return True
    except subprocess.CalledProcessError as error:
        print("[ERROR] 前端依赖安装失败，退出码：{}".format(error.returncode))
        return False
    except FileNotFoundError:
        print("[ERROR] 找不到 npm 或 npm.cmd，请确认 Node.js 已正确安装")
        return False


def parse_pdf(pdf_path=None):
    """解析 PDF 文件"""
    if pdf_path is None:
        pdf_path = DEFAULT_PDF

    if not pdf_path:
        print("[ERROR] 未找到可用的 PDF 文件")
        return False

    if not os.path.exists(pdf_path):
        print("[ERROR] 找不到 PDF 文件 {}".format(pdf_path))
        return False

    print("\n[INFO] 开始解析 PDF: {}".format(pdf_path))

    try:
        # 导入解析器
        sys.path.insert(0, str(PARSER_DIR))
        from pdf_parser import PDFQuestionParser

        parser = PDFQuestionParser(
            pdf_path=str(pdf_path),
            output_dir=str(PROJECT_ROOT / "data"),
            image_dir=str(PROJECT_ROOT / "images")
        )

        questions = parser.parse()
        parser.save_to_json()

        parsed_pdf = Path(pdf_path).resolve()
        runtime_config = ensure_runtime_config(interactive=False)
        try:
            runtime_config["default_pdf"] = str(parsed_pdf.relative_to(PROJECT_ROOT))
        except ValueError:
            runtime_config["default_pdf"] = str(parsed_pdf)
        write_runtime_config(runtime_config)

        stats = parser.get_statistics()
        print("\n[SUCCESS] 解析完成!")
        print("   总题目数：{}".format(stats['total_questions']))
        print("   含图片题目：{}".format(stats['with_images']))
        print("   选项完整题目：{}".format(stats['with_all_options']))

        return True

    except Exception as e:
        print("[ERROR] 解析失败：{}".format(str(e)))
        import traceback
        traceback.print_exc()
        return False


def ensure_config(interactive=False):
    """确保本地配置文件存在。"""
    return ensure_runtime_config(interactive=interactive)


def start_backend():
    """启动后端服务"""
    print("\n[INFO] 启动后端服务...")
    try:
        subprocess.run(build_backend_command(), cwd=BACKEND_DIR, check=True)
    except subprocess.CalledProcessError as error:
        print("[ERROR] 后端启动失败，退出码：{}".format(error.returncode))
        return False
    except FileNotFoundError:
        print("[ERROR] 找不到后端启动命令，请确认 Python 和 uvicorn 已安装")
        return False


def start_frontend():
    """启动前端开发服务器"""
    print("\n[INFO] 启动前端服务...")
    if not ensure_frontend_dependencies():
        return False
    try:
        subprocess.run(build_frontend_command(), cwd=FRONTEND_DIR, check=True)
    except subprocess.CalledProcessError as error:
        print("[ERROR] 前端启动失败，退出码：{}".format(error.returncode))
        print("[ERROR] 前端启动失败，请确保已安装 Node.js 和依赖")
        return False
    except FileNotFoundError:
        print("[ERROR] 找不到前端启动命令，请确认 Node.js 和 npm 已安装")
        return False


def start_all_services():
    """在同一个终端里启动前后端服务。"""
    print("\n[INFO] 启动后端服务...")
    backend_proc = None
    frontend_proc = None

    try:
        backend_proc = subprocess.Popen(build_backend_command(), cwd=BACKEND_DIR)
        time.sleep(2)
        if backend_proc.poll() is not None:
            print("[ERROR] 后端启动失败，退出码：{}".format(backend_proc.returncode))
            return False

        print("\n[INFO] 启动前端服务...")
        if not ensure_frontend_dependencies():
            return False
        frontend_proc = subprocess.Popen(build_frontend_command(), cwd=FRONTEND_DIR)
        print("\n[INFO] 服务已启动，按 Ctrl+C 可同时停止前后端。")

        while True:
            backend_code = backend_proc.poll()
            frontend_code = frontend_proc.poll()
            if backend_code is not None:
                print("[ERROR] 后端服务已退出，退出码：{}".format(backend_code))
                break
            if frontend_code is not None:
                print("[ERROR] 前端服务已退出，退出码：{}".format(frontend_code))
                break
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n[INFO] 收到停止信号，正在关闭服务...")
    except FileNotFoundError as error:
        print("[ERROR] 启动失败：{}".format(error))
        return False
    finally:
        for proc in (frontend_proc, backend_proc):
            if proc and proc.poll() is None:
                proc.terminate()
        for proc in (frontend_proc, backend_proc):
            if not proc:
                continue
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()

    return True


def install_dependencies():
    """安装依赖"""
    print("\n[INFO] 安装后端依赖...")
    subprocess.run([sys.executable, "-m", "pip", "install",
                   "-r", str(BACKEND_DIR / "requirements.txt")])

    print("\n[INFO] 安装前端依赖...")
    subprocess.run(build_frontend_install_command(), cwd=FRONTEND_DIR)


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="题库刷题系统")
    parser.add_argument("--parse", action="store_true", help="仅解析 PDF")
    parser.add_argument("--pdf", type=str, help="PDF 文件路径")
    parser.add_argument("--init-config", action="store_true", help="初始化本地配置")
    parser.add_argument("--install", action="store_true", help="安装依赖")
    parser.add_argument("--backend", action="store_true", help="仅启动后端")
    parser.add_argument("--frontend", action="store_true", help="仅启动前端")
    parser.add_argument("--all", action="store_true", help="启动所有服务")

    args = parser.parse_args()

    if args.install:
        install_dependencies()
        return

    config = None
    if args.init_config or args.parse or args.pdf or args.backend or args.all:
        config = ensure_config(interactive=True)
        global DEFAULT_PDF
        DEFAULT_PDF = get_default_pdf_path(config)

    if args.init_config:
        print("\n[INFO] 本地配置已初始化")
        return

    if args.parse or args.pdf:
        pdf_path = args.pdf if args.pdf else DEFAULT_PDF
        if parse_pdf(pdf_path):
            print("\n[INFO] 提示：现在可以启动后端服务了")
            print("   运行：python run.py --backend")
        return

    if args.backend:
        start_backend()
        return

    if args.frontend:
        start_frontend()
        return

    if args.all:
        start_all_services()
        return

    ensure_config(interactive=True)
    start_all_services()


if __name__ == "__main__":
    main()
