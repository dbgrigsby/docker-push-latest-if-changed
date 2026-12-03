FROM ubuntu:bionic

RUN rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/apt/lists/partial \
    && printf 'Packages: apt-index-base\n' > /var/lib/apt/lists/yelp_InRelease \
    && touch /var/lib/apt/lists/lock \
    && chmod 0640 /var/lib/apt/lists/lock \
    && chmod 0755 /var/lib/apt/lists \
    && chmod 000 /var/lib/apt/lists/partial \
    && chmod 0644 /var/lib/apt/lists/yelp_InRelease
