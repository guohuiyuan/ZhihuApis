FROM node:22-bookworm-slim AS js
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=js /usr/local/bin/node /usr/local/bin/node
COPY --from=js /app/node_modules ./node_modules
COPY . .

EXPOSE 5007
ENV PYTHONUNBUFFERED=1
ENV NODE_ENV=production
CMD ["python", "App.py"]
