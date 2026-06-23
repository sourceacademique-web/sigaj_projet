from django import template

from dashboard import tools

register = template.Library()


@register.filter
def format_severity(severity):
    return tools.format_severity(severity)
