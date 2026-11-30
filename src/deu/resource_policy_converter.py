from typing import Any
import copy
import csv
import psycopg
import sys
from psycopg.rows import dict_row

class ResourcePolicyConvert:
    # From dspace-api/src/main/java/org/dspace/core/Constants.java
    ACTION_IDS_DICT = {
        '0': 'READ',
        '1': 'WRITE',
        '2': '"OBSOLETE (DELETE)',
        '3': 'ADD',
        '4': 'REMOVE',
        '5': "WORKFLOW_STEP_1",
        '6': "WORKFLOW_STEP_2",
        '7': "WORKFLOW_STEP_3",
        '8': "WORKFLOW_ABORT",
        '9': "DEFAULT_BITSTREAM_READ",
        '10': "DEFAULT_ITEM_READ",
        '11': "ADMIN",
        '12': "WITHDRAWN_READ"
    }

    @classmethod
    def convert_action_id_to_description(cls, policy: dict) -> None:
        """
        Replaces the numeric action id in a ResourcePolicy with a text description.

        WARNING: This method modifies the given ResourcePolicy in place
        """
        if 'action_id' in policy:
            action_id_str = str(policy['action_id'])
            policy['action_id'] = cls.ACTION_IDS_DICT.get(action_id_str, action_id_str)

    # From dspace-api/src/main/java/org/dspace/core/Constants.java
    RESOURCE_TYPE_DICT = {
        '0': "BITSTREAM",
        '1': "BUNDLE",
        '3': "ITEM",
        '4': "COLLECTION",
        '5': "COMMUNITY",
        '6': "SITE",
        '7': "GROUP",
        '8': "EPERSON",
        '9': "LDN_MESSAGE"
    }


    @classmethod
    def convert_resource_type_to_description(cls, policy: dict) -> None:
        """
        Replaces the numeric resource type id in a ResourcePolicy with a text description.

        WARNING: This method modifies the given ResourcePolicy in place
        """
        if 'resource_type_id' in policy:
            resource_type_id_str = str(policy['resource_type_id'])
            policy['resource_type_id'] = cls.RESOURCE_TYPE_DICT.get(resource_type_id_str, resource_type_id_str)


    @classmethod
    def fetch_epersongroup_name(cls, cur: psycopg.Cursor[Any], uuid: str):
        sql_query = """
            SELECT name
            FROM epersongroup
            WHERE uuid = %(uuid)s;
        """
        sql_params = { 'uuid': uuid }

        cur.execute(sql_query, sql_params)
        results = cur.fetchall()
        row_count = len(results)
        if row_count > 1:
            raise Exception(f"More than one entry found for '{uuid}' group in 'epersongroup' table!")
        return results[0]['name']


    EPERSON_DICT = {}
    @classmethod
    def convert_epersongroup_uuid_to_description(cls, cur: psycopg.Cursor[Any], policy: dict) -> None:
        """
        Replaces the EPerson Group UUID in a ResourcePolicy with the EPerson Group name.

        WARNING: This method modifies the given ResourcePolicy in place
        """
        epersongroup_id = policy['epersongroup_id']
        eperson_description = epersongroup_id
        if epersongroup_id is not None:
            eperson_description = cls.EPERSON_DICT.get(epersongroup_id, None)
            if eperson_description is None:
                eperson_description = cls.fetch_epersongroup_name(cur, epersongroup_id)
            if eperson_description is not None:
                cls.EPERSON_DICT[epersongroup_id] = eperson_description

        policy['epersongroup_id'] = eperson_description


    @classmethod
    def convert_dates(cls, policy: dict) -> None:
        """
        Replaces the "start_date" and "end_date" in a ResourcePolicy string-formatted dates

        WARNING: This method modifies the given ResourcePolicy in place
        """
        start_date = policy['start_date']
        end_date = policy['end_date']

        DATE_FORMAT = "%Y-%m-%d"
        if start_date is not None:
            start_date_str = start_date.strftime(DATE_FORMAT)
            policy['start_date'] = start_date_str
        if end_date is not None:
            end_date_str = end_date.strftime(DATE_FORMAT)
            policy['end_date'] = end_date_str


    @classmethod
    def parse_resource_policy(cls, status: str, reason: str, cur: psycopg.Cursor[Any], base_url, policy) -> dict[str, str]:
        policy_clone = copy.deepcopy(policy)
        policy_clone['status'] = status
        policy_clone['reason'] = reason
        cls.convert_action_id_to_description(policy_clone)
        cls.convert_epersongroup_uuid_to_description(cur, policy_clone)
        cls.convert_dates(policy_clone)
        cls.convert_resource_type_to_description(policy_clone)
        cls.convert_uuid_to_url(cur, base_url, policy_clone)
        policy_clone['dspace_object'] = str(policy_clone['dspace_object'])
        return policy_clone

    @classmethod
    def output_resource_policies(cls, status: str, reason: str, cur: psycopg.Cursor[Any], base_url, policies: list[dict], output: str, skip_header=True):
        if len(policies) == 0:
            return

        csv_writer = None
        as_csv = (output == 'csv')
        if as_csv:
            sample_policy = policies[0]
            sample_parsed_policy = cls.parse_resource_policy(status, reason, cur, base_url, sample_policy)
            csv_writer = csv.DictWriter(sys.stdout, fieldnames=sample_parsed_policy.keys())
            if not skip_header:
                csv_writer.writeheader()

        for policy in policies:
            parsed_policy = cls.parse_resource_policy(status, reason, cur, base_url, policy)
            if csv_writer is not None:
                csv_writer.writerow(parsed_policy)
            else:
                print(parsed_policy)

    @classmethod
    def get_item_uuid_from_bitstream(cls, cur: psycopg.Cursor[Any], bitstream_uuid:str):
        sql_query = """
            SELECT i2b.item_id from item2bundle as i2b
            JOIN bundle2bitstream as b2b ON i2b.bundle_id = b2b.bundle_id
            JOIN bitstream as b ON b2b.bitstream_id = b.uuid
            WHERE b.uuid = %(uuid)s;
        """
        sql_params = { 'uuid': bitstream_uuid }

        cur.execute(sql_query, sql_params)
        results = cur.fetchall()
        row_count = len(results)
        if row_count == 0:
            return None
        if row_count > 1:
            raise Exception(f"More than one entry found for '{bitstream_uuid}'!")

        return results[0]['item_id']

    @classmethod
    def convert_uuid_to_url(cls, cur: psycopg.Cursor[Any], baseurl: str, policy: dict) -> None:
        """
        Replaces the DSpace Object UUID in a ResourcePolicy with a URL to the bitstream.

        WARNING: This method modifies the given ResourcePolicy in place
        """
        bitstream_uuid = policy['bitstream_uuid']
        resource_type = policy['resource_type_id']
        policy['item_uuid'] = None
        if resource_type == 0 or resource_type == "BITSTREAM" and bitstream_uuid is not None:
            policy['bitstream_uuid'] = f"{baseurl}/bitstreams/{bitstream_uuid}"
            item_uuid = cls.get_item_uuid_from_bitstream(cur, str(bitstream_uuid))
            if item_uuid is not None:
                policy['item_uuid'] = f"{baseurl}/items/{item_uuid}"
