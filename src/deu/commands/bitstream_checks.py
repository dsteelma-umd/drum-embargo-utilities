"""
Performs various sanity checks for bitstreams and embargoes
"""

import csv
import copy
import logging
import os
import psycopg
from psycopg.rows import dict_row
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dateutil import parser as date_parser
from pathlib import Path

import click
from codetiming import Timer
import requests

from deu.resource_policy_converter import ResourcePolicyConvert
from deu.batch import CsvWriter, JsonWriter, Writer, run_batch_dict
from deu.command_result import CommandResult
from typing import Any

logger = logging.getLogger(__name__)

def fetch_epersongroup_uuid(cur: psycopg.Cursor[Any], group_name: str):
    """
    Returns the UUID for the EPersonGroup with the given name
    """
    sql_query = """
        SELECT *
        FROM epersongroup
        WHERE name = %(group_name)s;
    """
    sql_params = { 'group_name': group_name }

    cur.execute(sql_query, sql_params)
    results = cur.fetchall()
    row_count = len(results)
    if row_count > 1:
        raise Exception(f"More than one entry found for '{group_name}' group in 'epersongroup' table!")
    return results[0]['uuid']


def fetch_resource_policies_for_dspace_object(cur: psycopg.Cursor[Any], dspace_object: str):
    """
    Returns the resource policies for the given "dspace_object" UUID
    """
    sql_query = """
            SELECT rp.*, b.uuid as bitstream_uuid
            FROM resourcepolicy rp
            LEFT JOIN
                bitstream b ON rp.dspace_object = b.uuid
            WHERE rp.dspace_object = %(dspace_object)s;
        """
    sql_params = { 'dspace_object': dspace_object }
    cur.execute(sql_query, sql_params)

    resource_policies = cur.fetchall()
    return resource_policies

def get_status_counts(policy_list: list[dict]) -> Counter:
    status_list = [entry.get('status') for entry in policy_list]
    return Counter(status_list)


def log_status_counts(status_counter: Counter[dict[str, int]]) -> None:
    for status, count in status_counter.items():
        logger.info(f"Status '{status}': {count} occurrences")

def get_total_count(status_counter: Counter) -> int:
    return sum(status_counter.values())

def verify_status_total(status_counter: Counter[dict[str, int]], total_resource_policies: int):
    total_status_count = get_total_count(status_counter)

    check_total_matches_policies_count = (total_status_count == total_resource_policies)
    if check_total_matches_policies_count:
        logger.info(f"MATCH: total_status_count ({total_status_count}) == total_resource_policies ({total_resource_policies})")
    else:
        logger.info(f"NO_MATCH: total_status_count ({total_status_count}) != total_resource_policies ({total_resource_policies})")


@click.command(help='Performs various sanity checks for bitstreams with embargoes')
@click.option('--baseurl', type=str, help="base hostname for URLS, i.e., 'https://drum-test.lib.umd.edu'")
@click.option('--output', default='json', help="output format, accepts 'json' (the default) or 'csv'")
@Timer(name='bitstream_checks', logger=logger.info)
def embargo_checks(baseurl: str, output: str) -> None:
    logger.info(f'Running {__name__} command')

    DB_CONFIG:dict = {
        "host": os.getenv("POSTGRES_HOST"),
        "port": os.getenv("POSTGRES_PORT"),
        "user": os.getenv("POSTGRES_USER"),
        "password": os.getenv("POSTGRES_PASSWORD")
    }

    conn = None
    results = None

    try:
        # 1. Establish the Connection
        logger.info("Attempting to connect to the database...")
        conn = psycopg.connect(**DB_CONFIG)

        ETD_EMBARGO_GROUP_NAME = 'ETD Embargo'
        ANONYMOUS_GROUP_NAME = 'Anonymous'
        CAMPUS_GROUP_NAME = 'Campus'

        # The cursor is used to execute SQL commands
        with conn.cursor(row_factory=dict_row) as cur:
            etd_embargo_group_uuid = fetch_epersongroup_uuid(cur, ETD_EMBARGO_GROUP_NAME)
            logger.info(f"'{ETD_EMBARGO_GROUP_NAME}' uuid = {etd_embargo_group_uuid}")

            anonymous_group_uuid = fetch_epersongroup_uuid(cur, ANONYMOUS_GROUP_NAME)
            logger.info(f"'{ANONYMOUS_GROUP_NAME}' uuid = {anonymous_group_uuid}")

            campus_group_uuid = fetch_epersongroup_uuid(cur, CAMPUS_GROUP_NAME)
            logger.info(f"'{CAMPUS_GROUP_NAME}' uuid = {campus_group_uuid}")

            # Retrieve all resource policies owned by ETD Embargo, with
            # associated bitstream UUID (if any)
            sql_query = """
                SELECT rp.*, b.uuid as bitstream_uuid
                FROM resourcepolicy rp
                LEFT JOIN
                    bitstream b ON rp.dspace_object = b.uuid
                WHERE rp.epersongroup_id = %(group)s
                ORDER BY rp.policy_id;
            """
            sql_params = { 'group': etd_embargo_group_uuid }
            cur.execute(sql_query, sql_params)

            resource_policies = cur.fetchall()
            total_num_resource_policies = len(resource_policies)

            logger.info(f"{total_num_resource_policies} resource policies with '{ETD_EMBARGO_GROUP_NAME}' group")

            # Status codes:
            #
            # HAS_BITSTREAM_UUID: (Good) Resource policy matches a bitstream UUID
            # NO_BITSTREAM_UUID: (Bad) Resource policy does not match a bitstream UUID
            # UNEXPECTED_RESOURCE_TYPE: (Bad) Resource policy that does not have a resource_type_id of BITSTREAM (0)


            # Get all ETD_EMBARGO resource policies and categorize as HAS_BITSTREAM_UUID (good)/NO_BITSTREAM_UUID (bad)
            # bitstream_uuid is empty, null, or empty string
            all_resource_policies: list[dict] = []
            for policy in resource_policies:
                clone: dict = copy.deepcopy(policy)
                bitstream_uuid = clone['bitstream_uuid']

                if (bitstream_uuid is None) or (bitstream_uuid == 'None') or (bitstream_uuid == ''):
                    clone['status'] = 'NO_BITSTREAM_UUID'
                    all_resource_policies.append(clone)
                else:
                    clone['status'] = 'HAS_BITSTREAM_UUID'
                    all_resource_policies.append(clone)


            status_counts:Counter[dict[str, int]] = get_status_counts(all_resource_policies)
            log_status_counts(status_counts)
            verify_status_total(status_counts, total_num_resource_policies)

            logger.info('------------------')
            #
            # FROM dspace-api/src/main/java/org/dspace/core/Constants.java
            # Resource type not BITSTREAM
            RESOURCE_TYPE_BITSTREAM = 0

            matched = False
            for resource_policy in all_resource_policies:
                if resource_policy['resource_type_id'] != RESOURCE_TYPE_BITSTREAM:
                    resource_policy['status'] = 'UNEXPECTED_RESOURCE_TYPE'
            status_counts:Counter[dict[str, int]] = get_status_counts(all_resource_policies)
            log_status_counts(status_counts)
            verify_status_total(status_counts, total_num_resource_policies)
            logger.info('------------------')











            # etd_embargo_no_dates = []
            # etd_embargo_start_dates_only = []
            # etd_embargo_end_dates_only = []
            # etd_embargo_both_dates = []

            # ACTION_READ = 0
            # ACTION_WITHDRAWN_READ = 12
            # etd_embargo_read_action = []
            # etd_embargo_withdrawn_read_action = []
            # etd_embargo_other_action = []

            # etd_embargo_without_dspace_object = []
            # etd_embargo_without_bitstream = []
            # etd_embargo_without_dspace_object_and_bitstream = []

            # for resource_policy in resource_policies:
            #     start_date = resource_policy['start_date']
            #     end_date = resource_policy['end_date']

            #     if start_date is None and end_date is None:
            #         etd_embargo_no_dates.append(resource_policy)
            #     elif start_date is not None and end_date is None:
            #         etd_embargo_start_dates_only.append(resource_policy)
            #     elif start_date is None and end_date is not None:
            #         etd_embargo_end_dates_only.append(resource_policy)
            #     elif start_date is not None and end_date is not None:
            #         etd_embargo_both_dates.append(resource_policy)
            #     else:
            #         raise Exception(f"Can't categorize start/end dates in {resource_policy}")

            #     action_id = resource_policy['action_id']
            #     if action_id == ACTION_READ:
            #         etd_embargo_read_action.append(resource_policy)
            #     elif action_id == ACTION_WITHDRAWN_READ == 12:
            #         etd_embargo_withdrawn_read_action.append(resource_policy)
            #     else:
            #         etd_embargo_other_action.append(resource_policy)

            #     dspace_object = resource_policy['dspace_object']
            #     bitstream_uuid = resource_policy['bitstream_uuid']

            #     if dspace_object is None and bitstream_uuid is None:
            #         etd_embargo_without_dspace_object_and_bitstream.append(resource_policy)
            #     elif dspace_object is None:
            #         etd_embargo_without_dspace_object.append(resource_policy)
            #     elif bitstream_uuid is None:
            #         etd_embargo_without_bitstream.append(resource_policy)


            # logger.info(f'OK: ETD Embargo resource policies with end dates only (Dated embargos) = {len(etd_embargo_end_dates_only)}')
            # logger.info(f'OK: ETD Embargo resource policies with no dates (Forever embargoes) = {len(etd_embargo_no_dates)}')
            # logger.info(f'OK: ETD Embargo resource policies with READ action = {len(etd_embargo_read_action)}')

            # logger.info(f'FAIL: ETD Embargo resource policies with start dates = {len(etd_embargo_start_dates_only)}')
            # #print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITH_START_DATE", cur, baseurl, etd_embargo_start_dates_only, output, skip_header=False)
            # #print("-------")

            # logger.info(f'FAIL: ETD Embargo resource policies with both dates = {len(etd_embargo_both_dates)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITH_START_AND_END_DATES", cur, baseurl, etd_embargo_both_dates, output)
            # # print("-------")

            # logger.info(f'FAIL: ETD Embargo resource policies with WITHDRAWN_READ action = {len(etd_embargo_withdrawn_read_action)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITH_WITHDRAWN_READ", cur, baseurl, etd_embargo_withdrawn_read_action, output)
            # # print("-------")

            # logger.info(f'FAIL: ETD Embargo resource policies with other action = {len(etd_embargo_other_action)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITH_OTHER_ACTION", cur, baseurl, etd_embargo_other_action, output)
            # # print("-------")

            # logger.info(f'FAIL: ETD Embargo without dspace_object and matching bitstream: {len(etd_embargo_without_dspace_object_and_bitstream)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITHOUT_DSPACE_OBJECT_AND_MATCHING_BITSTREAM", cur, baseurl, etd_embargo_without_dspace_object_and_bitstream, output)
            # # print("-------")

            # logger.info(f'FAIL: ETD Embargo without dspace_object: {len(etd_embargo_without_dspace_object)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITHOUT_DSPACE_OBJECT", cur, baseurl, etd_embargo_without_dspace_object, output)
            # # print("-------")

            # logger.info(f'FAIL: ETD Embargo without matching bitstream: {len(etd_embargo_without_bitstream)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "ETD_EMBARGO_WITHOUT_MATCHING_BITSTREAM", cur, baseurl, etd_embargo_without_bitstream, output)
            # # print("-------")

            # # Check that dated embargo bitstreams have an "Anonymous" READ resource policy with a matching date
            # dated_etd_embargo_no_dspace_object = []
            # dated_etd_embargo_with_one_policies = []
            # dated_etd_embargo_with_two_policies = []
            # dated_etd_embargo_valid_matching_policy = []
            # dated_etd_embargo_invalid_matching_policy = []
            # dated_etd_embargo_more_than_two_policies = []

            # for index, dated_etd_embargo in enumerate(etd_embargo_end_dates_only):
            #     if (index % 1000) == 0:
            #         logger.info(f'---{index} policies processed')

            #     dspace_object = dated_etd_embargo['dspace_object']
            #     resource_policies = fetch_resource_policies(cur, dspace_object)

            #     if len(resource_policies) == 0 and dated_etd_embargo['dspace_object'] is None:
            #         dated_etd_embargo_no_dspace_object.append(dated_etd_embargo)
            #     elif len(resource_policies) == 0:
            #         # Should never happen because we should at least have dated_etd_embargo
            #         raise Exception(f"No resource policy found for {dated_etd_embargo}")
            #     elif len(resource_policies) == 1:
            #         if (resource_policies[0] != dated_etd_embargo):
            #             # Should never happen because dated_etd_embargo should be returned
            #             raise Exception(f"One resource policy found that was not {dated_etd_embargo}")
            #         dated_etd_embargo_with_one_policies.append(dated_etd_embargo)
            #     elif len(resource_policies) == 2:
            #         if (resource_policies[0] != dated_etd_embargo and resource_policies[1] != dated_etd_embargo):
            #             # Should never happen because dated_etd_embargo should be one of the policiesreturned
            #             raise Exception(f"Two resource policies found but not {dated_etd_embargo}")
            #         dated_etd_embargo_with_two_policies.append(dated_etd_embargo)
            #         expected_date = dated_etd_embargo['end_date']
            #         for rp in resource_policies:
            #             if rp['policy_id'] == dated_etd_embargo['policy_id']:
            #                 continue
            #             matching_policy_action = rp['action_id']
            #             matching_policy_group = rp['epersongroup_id']
            #             matching_start_date = rp['start_date']
            #             matching_end_date = rp['end_date']
            #             matching_type = rp['rptype']
            #             matching_name = rp['rpname']

            #             # Valid matching action
            #             if (matching_start_date == expected_date
            #                 and (matching_policy_group == anonymous_group_uuid or matching_policy_group == campus_group_uuid)
            #                 and matching_policy_action == ACTION_READ
            #                 and matching_end_date is None
            #                 # and matching_type is None
            #                 and (matching_name is None or matching_name == '')):
            #                 dated_etd_embargo_valid_matching_policy.append(dated_etd_embargo)
            #             else:
            #                 dated_etd_embargo_invalid_matching_policy.append(dated_etd_embargo)
            #     elif len(resource_policies) > 2:
            #         dated_etd_embargo_more_than_two_policies.append(dated_etd_embargo)

            # logger.info(f'OK: dated_etd_embargo with valid matching policy: {len(dated_etd_embargo_valid_matching_policy)}')
            # logger.info(f'FAIL: dated_etd_embargo with no dspace_object: {len(dated_etd_embargo_no_dspace_object)}')
            # # Covered by ETD_EMBARGO_WITHOUT_DSPACE_OBJECT_AND_MATCHING_BITSTREAM
            # #ResourcePolicyConvert.output_resource_policies("FAIL", "DATED_ETD_EMBARGO_WITH_NO_DSPACE_OBJECT", cur, baseurl, dated_etd_embargo_no_dspace_object)
            # logger.info(f'FAIL: dated_etd_embargo with invalid matching policy: {len(dated_etd_embargo_invalid_matching_policy)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "DATED_ETD_EMBARGO_WITH_INVALID_MATCHING_POLICY", cur, baseurl, dated_etd_embargo_invalid_matching_policy, output)
            # # print("-------")
            # logger.info(f'FAIL: dated_etd_embargo with one resource policy: {len(dated_etd_embargo_with_one_policies)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "DATED_ETD_EMBARGO_WITH_ONE_RESOURCE_POLICY", cur, baseurl, dated_etd_embargo_with_one_policies, output)
            # # print("-------")
            # logger.info(f'FAIL: dated_etd_embargo with more than two matching policies: {len(dated_etd_embargo_more_than_two_policies)}')
            # # print("-------")
            # ResourcePolicyConvert.output_resource_policies("FAIL", "DATED_ETD_EMBARGO_WITH_MORE_THEN_TWO_RESOURCE_POLICIES",cur, baseurl, dated_etd_embargo_more_than_two_policies, output)
            # # print("-------")

            # # Check that forever embargo bitstreams only have a single "ETD Embargo" READ resource policy with no date
            # forever_etd_embargo_no_dspace_object = []
            # forever_etd_embargo_with_one_policy = []
            # forever_etd_embargo_more_than_one_policy = []
            # with conn.cursor(row_factory=dict_row) as cur:
            #     for index, forever_etd_embargo in enumerate(etd_embargo_no_dates):
            #         if (index % 100) == 0:
            #             logger.info(f'---{index} policies processed')

            #         dspace_object = forever_etd_embargo['dspace_object']
            #         resource_policies = fetch_resource_policies(cur, dspace_object)

            #         if len(resource_policies) == 0 and forever_etd_embargo['dspace_object'] is None:
            #             forever_etd_embargo_no_dspace_object.append(forever_etd_embargo)
            #         elif len(resource_policies) == 0:
            #             # Should never happen because we should at least have forever_etd_embargo
            #             raise Exception(f"No resource policy found for {forever_etd_embargo}")
            #         elif len(resource_policies) == 1:
            #             if (resource_policies[0] != forever_etd_embargo):
            #                 # Should never happen because dated_etd_embargo should be returned
            #                 raise Exception(f"One resource policy found that was not {forever_etd_embargo}")
            #             forever_etd_embargo_with_one_policy.append(forever_etd_embargo)
            #         else:
            #             forever_etd_embargo_more_than_one_policy.append(forever_etd_embargo)
            # logger.info(f'OK: forever_etd_embargo with one policy: {len(forever_etd_embargo_with_one_policy)}')
            # # Covered by ETD_EMBARGO_WITHOUT_DSPACE_OBJECT_AND_MATCHING_BITSTREAM
            # #logger.info(f'FAIL: forever_etd_embargo with no dspace_object: {len(forever_etd_embargo_no_dspace_object)}')
            # #ResourcePolicyConvert.output_resource_policies("FAIL", "FOREVER_ETD_EMBARGO_WITH_NO_DSPACE_OBJECT", cur, baseurl, forever_etd_embargo_no_dspace_object, output)
            # logger.info(f'FAIL: forever_etd_embargo with more than one matching policies: {len(forever_etd_embargo_more_than_one_policy)}')
            # ResourcePolicyConvert.output_resource_policies("FAIL", "FOREVER_ETD_EMBARGO_WITH_MORE_THAN_ONE_RESOURCE_POLICY", cur, baseurl, forever_etd_embargo_more_than_one_policy, output)


    except psycopg.OperationalError as e:
        logger.error("\n--- ERROR ---")
        logger.error(f"Database connection failed. Check your credentials and if PostgreSQL is running.")
        logger.error(f"Details: {e}")
    except Exception as e:
        logger.error(f"An unexpected error occurred: {e}")
    finally:
        # 4. Clean up the connection (MUST be done, even if an error occurs)
        if conn:
            conn.close()
            logger.debug("\nConnection closed successfully.")

    ##return results


