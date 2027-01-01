FROM osixia/openldap:1.5.0
COPY bootstrap/ .../ldif/custom/
COPY certs/ca.crt certs/ldap.crt certs/ldap.key .../certs/
RUN chown -R openldap:openldap ...