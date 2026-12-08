"""Diagnóstico SMTP sin enviar correos ni acceder a MySQL.
Ejecutar desde Back: python -m scripts.comprobar_smtp [--conectar].
"""
import argparse
import smtplib
import ssl

from app.core.config import get_settings


def comprobar(conectar=False):
    s = get_settings()
    if not s.MAIL_SERVER.strip() or not s.MAIL_FROM:
        raise ValueError('Faltan servidor y remitente SMTP.')
    if not s.MAIL_VALIDATE_CERTS or s.MAIL_STARTTLS == s.MAIL_SSL_TLS:
        raise ValueError('Utiliza TLS con validación de certificados.')
    if s.MAIL_USE_CREDENTIALS and (not s.MAIL_USERNAME.strip() or not s.MAIL_PASSWORD.get_secret_value().strip()):
        raise ValueError('Faltan credenciales SMTP.')
    if not conectar:
        print('Configuración SMTP válida. No se realizó conexión ni envío.')
        return
    context = ssl.create_default_context()
    timeout = min(s.MAIL_SEND_TIMEOUT_SECONDS, 15)
    if s.MAIL_SSL_TLS:
        client = smtplib.SMTP_SSL(s.MAIL_SERVER, s.MAIL_PORT, timeout=timeout, context=context)
    else:
        client = smtplib.SMTP(s.MAIL_SERVER, s.MAIL_PORT, timeout=timeout)
    with client:
        client.ehlo()
        if s.MAIL_STARTTLS:
            client.starttls(context=context)
            client.ehlo()
        if s.MAIL_USE_CREDENTIALS:
            client.login(s.MAIL_USERNAME, s.MAIL_PASSWORD.get_secret_value())
        client.noop()
    print('Conexión TLS y autenticación SMTP comprobadas (si configurada). No se enviaron mensajes.')


def main():
    parser = argparse.ArgumentParser(description='Comprobación SMTP sin envío de mensajes')
    parser.add_argument('--conectar', action='store_true', help='Abrir conexión TLS real y autenticar sin enviar correo')
    args = parser.parse_args()
    try:
        comprobar(args.conectar)
    except Exception as error:
        # No imprimir respuestas del servidor, configuración ni credenciales.
        print(f'Comprobación SMTP fallida: {type(error).__name__}. Revisa configuración, acceso y TLS.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
