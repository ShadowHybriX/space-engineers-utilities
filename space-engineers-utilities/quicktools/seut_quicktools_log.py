"""Sends the results of the fork's tools to the SEUT Notifications and log"""
from ..seut_errors import seut_report


def log_success(operator, context, message: str):
    seut_report(operator, context, 'INFO', True, 'I024', message)


def log_warning(operator, context, message: str, fix: str):
    seut_report(operator, context, 'WARNING', True, 'W022', message, fix)


def log_error(operator, context, message: str, fix: str):
    seut_report(operator, context, 'ERROR', True, 'E057', message, fix)
