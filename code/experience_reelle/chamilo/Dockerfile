# Chamilo 1.11 (PHP 7.4 + Apache). L'archive officielle contient le plugin
# « Experience API (xAPI) » ; rien d'autre à télécharger.
FROM php:7.4-apache

# Extensions PHP demandées par l'installateur de Chamilo.
# Debian 11 (bullseye), base de l'image PHP 7.4, n'est plus suivie : ses dépôts habituels
# renvoient des paquets introuvables (404). On utilise donc une copie figée et complète des
# dépôts au 1er août 2026 (snapshot.debian.org), qui ne changera plus.
ARG DEBIAN_SNAPSHOT=20260801T000000Z
RUN set -eux; \
    printf '%s\n' \
      "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT} bullseye main" \
      "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/${DEBIAN_SNAPSHOT} bullseye-security main" \
      > /etc/apt/sources.list; \
    rm -f /etc/apt/sources.list.d/*; \
    apt-get -o Acquire::Retries=10 update; \
    apt-get -o Acquire::Retries=10 install -y --no-install-recommends \
        libpng-dev libjpeg62-turbo-dev libfreetype6-dev libicu-dev libzip-dev libxml2-dev unzip; \
    docker-php-ext-configure gd --with-freetype --with-jpeg; \
    docker-php-ext-install -j"$(nproc)" gd intl zip pdo_mysql mysqli opcache soap bcmath; \
    a2enmod rewrite; \
    sed -ri 's/AllowOverride None/AllowOverride All/g' /etc/apache2/apache2.conf; \
    rm -rf /var/lib/apt/lists/*

COPY chamilo.ini /usr/local/etc/php/conf.d/chamilo.ini

# Archive officielle de Chamilo (environ 370 Mo)
ARG CHAMILO_VERSION=1.11.38
RUN set -eux; \
    # Connexion lente ou instable : jusqu'à 20 reprises, en continuant le téléchargement là où il s'est arrêté
    for i in $(seq 1 20); do \
      if curl -fSL --retry 5 --retry-delay 10 -C - -o /tmp/chamilo.tar.gz \
           "https://github.com/chamilo/chamilo-lms/releases/download/v${CHAMILO_VERSION}/chamilo-${CHAMILO_VERSION}.tar.gz"; then \
        if gzip -t /tmp/chamilo.tar.gz; then break; fi; \
        rm -f /tmp/chamilo.tar.gz; \
      fi; \
      echo "Téléchargement interrompu, reprise ($i/20)"; sleep 10; \
    done; \
    tar -xzf /tmp/chamilo.tar.gz -C /var/www/html --strip-components=1; \
    rm /tmp/chamilo.tar.gz; \
    chown -R www-data:www-data /var/www/html
