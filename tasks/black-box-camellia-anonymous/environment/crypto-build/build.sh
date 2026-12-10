#!/bin/bash
# camellia crypto rebuild, step 2/3: the effective final build recipe of 2026-11-14, replayed in one pass.
# Original: scripts/build-deps.sh + resume-deps.sh (nettle, libgcrypt, krb5, GnuTLS incl. the manual
# config.status --recheck / autoheader / config.status fix-up), final-openssl-3.0.13.sh, build-jitter-final-ssl.sh.
# Every original script ran from the builder's WORKDIR /app, which dpkg-buildflags writes into -ffile-prefix-map.
# SOURCE_DATE_EPOCH pins the OpenSSL "built on" stamps to the original builds (buildinf.h of the first configure).
set -euxo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
cd /app

deps() (
  export DEB_BUILD_MAINT_OPTIONS='hardening=+bindnow'
  export CFLAGS="$(dpkg-buildflags --get CFLAGS)" CPPFLAGS="$(dpkg-buildflags --get CPPFLAGS)" LDFLAGS="$(dpkg-buildflags --get LDFLAGS)"
  cd /work/build
  mkdir -p out-nettle out-gcrypt out-krb5 out-gnutls
  # nettle ran three times in the original (build-deps.sh and its two re-runs). The first make regenerates config.h.in
  # (autoheader, patched configure.ac) and config.h after the objects were compiled; the second recompiles them.
  for pass in 1 2 3; do
    cd /work/build/out-nettle
    ../nettle-3.9.1/configure --prefix=/usr --libdir=/usr/lib/x86_64-linux-gnu --enable-fat
    make -j4 libnettle.so libhogweed.so
    make install-here DESTDIR=/work/build/nettle-stage
  done
  cd ../out-gcrypt
  ../libgcrypt20-1.10.3/configure --prefix=/usr --libdir=/usr/lib/x86_64-linux-gnu --enable-noexecstack --enable-ld-version-script --enable-static --enable-marvin-workaround --enable-ciphers=arcfour,blowfish,cast5,des,aes,twofish,serpent,rfc2268,seed,idea,salsa20,gost28147,chacha20,sm4
  make -j4 -C compat
  make -j4 -C mpi
  make -j4 -C random
  make -j4 -C cipher
  make -j4 -C src
  cd ../out-krb5
  ../krb5-1.20.1/src/configure --prefix=/usr --libdir=/usr/lib/x86_64-linux-gnu --disable-rpath --enable-shared --without-ldap --without-tcl --without-keyutils --sysconfdir=/etc --localstatedir=/etc
  make -j4 -C util/support
  make -j4 -C util/et
  make -j4 -C util/profile includes
  make -j4 -C include
  make -j4 -C lib/crypto/krb
  make -j4 -C lib/crypto/builtin
  make -j4 -C lib/crypto/openssl
  make -j4 -C lib/crypto all-liblinks
  cd ../out-gnutls
  export NETTLE_CFLAGS='-I/work/build/nettle-stage/usr/include'
  export NETTLE_LIBS='-L/work/build/nettle-stage/usr/lib/x86_64-linux-gnu -lnettle'
  export HOGWEED_CFLAGS="$NETTLE_CFLAGS"
  export HOGWEED_LIBS='-L/work/build/nettle-stage/usr/lib/x86_64-linux-gnu -lhogweed'
  export CPPFLAGS="$CPPFLAGS $NETTLE_CFLAGS"
  export LDFLAGS="$LDFLAGS -L/work/build/nettle-stage/usr/lib/x86_64-linux-gnu"
  ../gnutls28-3.8.3/configure --prefix=/usr --libdir=/usr/lib/x86_64-linux-gnu --enable-ld-version-script --enable-cxx --disable-rpath --enable-libdane --without-tpm --enable-openssl-compatibility --disable-silent-rules --with-unbound-root-key-file=/usr/share/dns/root.key --with-default-trust-store-file=/etc/ssl/certs/ca-certificates.crt --with-packager=Debian --with-packager-version=3.8.3-1.1ubuntu3.6 --with-default-priority-string='NORMAL:-VERS-ALL:+VERS-TLS1.3:+VERS-TLS1.2:+VERS-DTLS1.2:%PROFILE_MEDIUM' --disable-doc --disable-gtk-doc
  # first pass regenerates the autotools files (Ubuntu patches touch configure.ac) and stops on GNUTLSDOMAIN,
  # because config.h.in predates the patched configure.ac; the original fixed it with autoheader + config.status
  make -j4 -C gl
  make -j4 -C lib || true
  /bin/bash ./config.status --recheck
  make -j4 -C gl
  make -j4 -C lib || true
  (cd ../gnutls28-3.8.3 && autoheader)
  /bin/bash ./config.status
  make -j4 -C gl
  make -j4 -C lib
)

openssl_3013() (
  cd /work/build && mkdir -p out-3.0.13 && cd out-3.0.13
  export DEB_BUILD_MAINT_OPTIONS='hardening=+all future=+lfs optimize=-lto'
  export CFLAGS="$(dpkg-buildflags --get CFLAGS)" CPPFLAGS="$(dpkg-buildflags --get CPPFLAGS)" LDFLAGS="$(dpkg-buildflags --get LDFLAGS)"
  export SOURCE_DATE_EPOCH=1794643488   # Sat Nov 14 08:04:48 2026 UTC
  ../openssl-3.0.13/Configure shared --prefix=/usr --openssldir=/usr/lib/ssl --libdir=lib/x86_64-linux-gnu no-idea no-mdc2 no-rc5 no-zlib no-ssl3 enable-unit-test no-ssl3-method enable-rfc3779 enable-cms no-capieng no-rdrand enable-ec_nistp_64_gcc_128 no-camellia debian-amd64
  make -j4 build_sw
)

openssl_355() (
  # build-openssl-ubuntu-3.5.5.sh installed libzstd-dev at this point
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends $(grep '^libzstd-dev=' /work/camellia-crypto/packages.txt)
  mkdir -p /work/build/ubuntu-3.5.5/out && cd /work/build/ubuntu-3.5.5/out
  export DEB_BUILD_MAINT_OPTIONS='hardening=+all future=+lfs optimize=-lto'
  export CFLAGS="$(dpkg-buildflags --get CFLAGS)" CPPFLAGS="$(dpkg-buildflags --get CPPFLAGS)" LDFLAGS="$(dpkg-buildflags --get LDFLAGS)"
  export SOURCE_DATE_EPOCH=1794644044   # Sat Nov 14 08:14:04 2026 UTC
  # crypto/buildinf.h (compiler-flags string) dates from the earlier resume-openssl-ubuntu-3.5.5.sh configuration;
  # it depends only on mkbuildinf.pl, so the final re-configure kept it
  ../openssl-3.5.5/Configure shared --prefix=/usr --openssldir=/usr/lib/ssl --libdir=lib/x86_64-linux-gnu no-idea no-mdc2 no-rc5 zlib enable-zstd no-ssl3 no-ssl3-method enable-rfc3779 enable-cms no-capieng no-rdrand enable-ec_nistp_64_gcc_128 no-camellia debian-amd64
  make crypto/buildinf.h
  (cd /work/build/jitterentropy-library-3.6.3 && env -u CFLAGS -u CPPFLAGS -u LDFLAGS -u DEB_BUILD_MAINT_OPTIONS -u SOURCE_DATE_EPOCH make -j4 libjitterentropy.a)
  ../openssl-3.5.5/Configure shared --prefix=/usr --openssldir=/usr/lib/ssl --libdir=lib/x86_64-linux-gnu no-idea no-mdc2 no-rc5 no-ssl3 enable-unit-test no-ssl3-method enable-rfc3779 enable-cms no-capieng no-rdrand enable-tfo enable-zstd enable-zlib no-fips enable-jitter --with-jitter-include=/work/build/jitterentropy-library-3.6.3 --with-jitter-lib=/work/build/jitterentropy-library-3.6.3 enable-ec_nistp_64_gcc_128 no-camellia debian-amd64
  make -j4 build_sw
)

deps
openssl_3013
openssl_355
