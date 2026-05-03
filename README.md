# PDF 题库解析系统

适用于软考、NISP 等 PDF 题库的解析与刷题系统。项目支持上传 PDF 后自动提取题号、题干、选项和配图，并在网页中直接切换题库、在线刷题和统计学习记录。

## 适用场景

- 软考 PDF 题库
- NISP PDF 题库
- 其他排版较规范的单选题题库 PDF

## 支持的 PDF 类型

- 文本型 PDF：支持较好，适合直接解析题干、选项和图片
- 含配图题目：支持提取并按题目位置自动关联
- 扫描版或纯图片型 PDF：通常需要先做 OCR，再导入本系统

说明：本项目当前更适合题号、选项格式比较稳定的题库 PDF。

类似这种:**题目**,**图片**,**答案**,**解析**

![image.png](https://raw.githubusercontent.com/hzhsec/upload/main/20260503215727929.png)

## 功能特性

- 上传 PDF 并重新解析题库
- 自动提取题干、选项、答案关联图片
- 在线顺序刷题、错题练习、考试模式
- 保存答题记录、错题本和学习进度
- 支持 AI 讲解配置与缓存
- 适合本地自用，也适合整理成 GitHub 项目继续开发

## 项目结构

```text
pdf-exam-bank/
├── backend/                 # FastAPI 后端
├── frontend/                # Vue 3 前端
├── parser/                  # PDF 解析器
├── data/                    # 解析后的题目数据
├── images/                  # 题目图片
├── uploads/                 # 上传的 PDF 缓存
├── conf.example.txt         # 本地配置示例
├── run.py                   # 唯一启动入口
├── runtime_config.py        # 本地配置读取逻辑
└── .gitignore
```

## 环境要求

- Python 3.8+
- Node.js 16+
- npm

## 安装依赖

```bash
pip install -r backend/requirements.txt
cd frontend
npm install
cd ..
```

## 启动方式

直接使用：

```bash
python run.py
```

说明：

- 首次启动如果没有 `conf.txt`，命令行会提示输入用户名和密码
- 启动后会同时拉起后端和前端
- 停止时在当前终端按 `Ctrl+C`

默认地址：

- 前端：http://localhost:3000
- 后端：http://localhost:8000
- API 文档：http://localhost:8000/docs

## 使用流程

1. 执行 `python run.py`
2. 打开浏览器进入前端页面
3. 首次进入后点击“题库管理”
4. 选择本地 PDF 并上传解析
5. 解析完成后即可开始刷题

## 可选命令

```bash
python run.py --install              # 安装依赖
python run.py --backend              # 仅启动后端
python run.py --frontend             # 仅启动前端
python run.py --parse --pdf 路径.pdf  # 命令行手动解析 PDF
```

## 配置文件

项目运行时会在根目录生成 `conf.txt`，用于保存：

- 登录用户名
- 登录密码
- 当前默认题库 PDF 路径

仓库中只保留 `conf.example.txt`，不会提交你的本地配置、题库数据、数据库或 API Key。

## 说明

- `backend/question_bank.db` 为本地 SQLite 数据库
- `data/questions.json` 为解析后的题目数据
- `images/` 为题目配图输出目录
- `uploads/` 为上传 PDF 的临时缓存目录

这些运行期文件都已加入 `.gitignore`。
