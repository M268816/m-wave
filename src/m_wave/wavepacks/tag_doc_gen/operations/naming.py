# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Naming rules. Pure functions of the settings, so each rule is one line and
one test.

    tag_prefix      USJA_<department>_<equipment>_
    kepware_prefix  <node id prefix><channel>.<device>.
    node_id         kepware_prefix + tag name
    stream_id       tag_prefix + tag name
    instrument_tag  node_id without the node id prefix
"""

from m_wave.wavepacks.tag_doc_gen.models import TagSettings

CONFIG_STRING_PREFIX = "\\\\%Server%\\%@Tag Prefix%"  # \\%Server%\%@Tag Prefix%


def tag_prefix(settings: TagSettings) -> str:
    return f"{settings.site_code}_{settings.department_code}_{settings.equipment_code}_"


def kepware_prefix(settings: TagSettings) -> str:
    return (
        f"{settings.node_id_prefix}{settings.kepware_channel}."
        f"{settings.kepware_device}."
    )


def node_id(settings: TagSettings, tag_name: str) -> str:
    return kepware_prefix(settings) + tag_name


def stream_id(settings: TagSettings, tag_name: str) -> str:
    return tag_prefix(settings) + tag_name


def pi_tag_name(settings: TagSettings, tag_name: str) -> str:
    return tag_prefix(settings) + tag_name


def instrument_tag(settings: TagSettings, tag_name: str) -> str:
    """
    The node ID without its prefix. The old code sliced off the first 7
    characters (`node_id[7:]`), which only worked while the prefix was exactly
    "ns=2;s=". This removes whatever prefix is configured.
    """
    return node_id(settings, tag_name).removeprefix(settings.node_id_prefix)


def config_string(attribute: str) -> str:
    return CONFIG_STRING_PREFIX + attribute
