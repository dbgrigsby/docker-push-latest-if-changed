FROM    nginx:1
COPY    dummy_deb_package /dummy_deb_package
RUN     chmod g-s /dummy_deb_package/DEBIAN \
        && dpkg --build /dummy_deb_package /usr/share/nginx/html/dummy.deb
