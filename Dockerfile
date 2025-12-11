FROM python:3.13-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libssl-dev libffi-dev libpq-dev \
    curl wget git unzip \
    nmap dnsutils iputils-ping netcat-traditional \
    gobuster hydra john gdb binwalk exiftool foremost steghide checksec ruby ruby-dev libcurl4-openssl-dev libxml2 libxml2-dev libxslt-dev perl libnet-ssleay-perl libwhisker2-perl liblwp-protocol-https-perl \
    binutils \
    golang-go \
    pkg-config \
    libpcap-dev \
    && rm -rf /var/lib/apt/lists/*

# Install hash-identifier manually
RUN git clone https://github.com/blackploit/hash-identifier.git /opt/hash-identifier && \
    ln -s /opt/hash-identifier/hash-id.py /usr/local/bin/hash-identifier && \
    chmod +x /usr/local/bin/hash-identifier

# nikto (perl)
RUN git clone https://github.com/sullo/nikto.git /opt/nikto && \
    ln -s /opt/nikto/program/nikto.pl /usr/local/bin/nikto

# masscan
RUN git clone https://github.com/robertdavidgraham/masscan.git /opt/masscan && \
    cd /opt/masscan && make && ln -s /opt/masscan/bin/masscan /usr/local/bin/masscan

# Set Go env and ensure go binaries are on PATH
ENV GOPATH=/root/go
ENV PATH=${GOPATH}/bin:/usr/local/go/bin:$PATH

# Set working directory
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Install additional reconnaissance tooling (Go, Python, Ruby based)
# create GOPATH bin directory
RUN mkdir -p ${GOPATH}/bin

# Install Go-based tools (use go install; tolerate failures)
RUN set -eux; \
    go install github.com/RustScan/RustScan@latest || true; \
    go install github.com/OWASP/Amass/v3/...@latest || true; \
    go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest || true; \
    go install github.com/projectdiscovery/nuclei/v2/cmd/nuclei@latest || true; \
    go install github.com/hahwul/dalfox/v2@latest || true; \
    go install github.com/ffuf/ffuf@latest || true; \
    go install github.com/projectdiscovery/httpx/cmd/httpx@latest || true; \
    go install github.com/projectdiscovery/katana/cmd/katana@latest || true; \
    # clear go build cache
    rm -rf /root/.cache/go-build || true

# Install Python-based tools
RUN pip install --no-cache-dir theHarvester dirsearch || true

# Clone AutoRecon script repository for optional use
RUN if [ ! -d /opt/AutoRecon ]; then git clone https://github.com/Tib3rius/AutoRecon.git /opt/AutoRecon || true; fi

# Install Ruby-based tools
RUN gem install wpscan --no-document || true

EXPOSE 8888

CMD ["python", "hexstrike_server.py"]
