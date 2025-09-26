# app.py
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import os, sys, subprocess
from pathlib import Path

# -------------------- 基本设置 --------------------
API_PORT = 5001
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"

app = Flask(__name__)
# 开发期放开 CORS；如果要收紧，把 origins 改成你的前端地址
CORS(app, resources={r"/api/*": {"origins": "*"}})

# -------------------- 辅助 --------------------
def csv_path_for_gene(gene: str) -> Path:
    return OUTPUT_DIR / f"{gene}_final.csv"

def make_download_url(gene: str) -> str:
    # 动态拼接当前主机:端口，避免写死 localhost
    base = request.host_url.rstrip("/")
    return f"{base}/api/download?gene={gene}"

# -------------------- 路由 --------------------
@app.get("/")
def index():
    return {
        "message": "UTR API is running",
        "endpoints": {
            "POST /api/generate": {
                "gene": "TP53", "length": 80, "num": 10, "gc_min": 0.6, "gc_max": 0.6
            },
            "GET /api/download?gene=TP53": "download the CSV"
        }
    }

@app.get("/favicon.ico")
def favicon():
    # 避免控制台 404 噪音
    return ("", 204)

@app.post("/api/generate")
def api_generate():
    try:
        data = request.get_json(force=True) or {}
        gene   = str(data.get("gene", "")).strip()
        length = int(data.get("length", 80))
        num    = int(data.get("num", 10))
        gc_min = float(data.get("gc_min", 0.6))
        gc_max = float(data.get("gc_max", 0.6))
        if not gene:
            return jsonify({"status": "error", "message": "Gene name is required"}), 400

        # 构建命令：注意 --gc_min / --gc_max 必须是【双横线】
        cmd = [
            sys.executable,
            str(BASE_DIR / "runV2.py"),
            "-g", gene,
            "-l", str(length),
            "-n", str(num),
            "--gc_min", str(gc_min),
            "--gc_max", str(gc_max),
        ]

        # 运行并捕获输出，便于排错
        completed = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("[runV2 CMD]", " ".join(cmd))
        if completed.stdout:
            print("[runV2 STDOUT]\n", completed.stdout)
        if completed.stderr:
            print("[runV2 STDERR]\n", completed.stderr)

        csv_path = csv_path_for_gene(gene)
        if not csv_path.exists():
            return jsonify({
                "status": "error",
                "message": f"Expected output not found: {csv_path}",
                "stdout": completed.stdout,
                "stderr": completed.stderr
            }), 500

        return jsonify({
            "status": "ok",
            "download_url": make_download_url(gene)
        }), 200

    except subprocess.CalledProcessError as e:
        return jsonify({
            "status": "error",
            "message": e.stderr or str(e),
            "returncode": e.returncode
        }), 500
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.get("/api/download")
def api_download():
    gene = request.args.get("gene", "").strip()
    if not gene:
        return jsonify({"status": "error", "message": "gene query param required"}), 400

    path = csv_path_for_gene(gene)
    if not path.exists():
        return jsonify({"status": "not_found", "message": f"{path} not found"}), 404

    return send_file(str(path), as_attachment=True, download_name=f"{gene}_final.csv")

# -------------------- 启动 --------------------
if __name__ == "__main__":
    print("[UTR API] Python:", sys.executable)
    print("[UTR API] Base Dir:", BASE_DIR)
    app.run(port=API_PORT, debug=True)
