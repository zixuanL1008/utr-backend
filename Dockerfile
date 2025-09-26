FROM python:3.10-slim

ENV PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 系统依赖 + RNAfold（viennarna）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl ca-certificates git viennarna && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖再拷代码，利用缓存
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# 拷贝项目代码和模型权重
COPY . .

# Render/Railway 会传 PORT；本地兜底 5001
ENV PORT=5001
EXPOSE 5001

# 用 sh -c 才能展开环境变量
CMD ["sh","-c","gunicorn -w 2 -k gthread -b 0.0.0.0: app:app"]
