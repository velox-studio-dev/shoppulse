FROM apify/actor-python:3.12

WORKDIR /usr/src/app

COPY pyproject.toml README.md LICENSE ./
COPY shoppulse ./shoppulse
COPY src ./src
COPY .actor ./.actor

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir ".[apify]"

CMD ["python3", "-m", "src.apify_main"]
