# Smarty API as a container, for `docker run` locally or any container host.
#
# The INDB food table is built during the image build and stays inside the image. INDB has no licence that
# allows redistribution, so push this image only to a private registry.
#
#   docker build -t smarty-api backend
#   docker run --rm -p 8080:8080 -e DATABASE_URL=... -e JWT_SECRET=... smarty-api

FROM python:3.12-slim AS foods
WORKDIR /build
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt pandas openpyxl
COPY nutrition_data ./nutrition_data
RUN python -m nutrition_data.build_food_db

FROM python:3.12-slim
ARG GIT_COMMIT=local
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    ENVIRONMENT=production \
    GIT_COMMIT=${GIT_COMMIT}
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY migrations ./migrations
COPY nutrition_data ./nutrition_data
COPY --from=foods /build/nutrition_data/generated/foods.json ./nutrition_data/generated/foods.json
COPY app ./app
# Compile now so a fresh container skips compiling every module on start.
RUN python -m compileall -q /app && useradd --no-create-home --uid 10001 smarty
USER smarty
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
