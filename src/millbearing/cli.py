import argparse
import json
from pathlib import Path
from .workflow import Session,rolling_DEFAULT_INPUT,rolling_DEFAULT_CLOCK
from .profile import rolling_BASE_CAPACITY
from .maintenance_permit.service import rolling_export_plan
from .measurement_uncertainty.service import rolling_coerce_profile
from .measurement_uncertainty.contracts import rolling_FIELD_KEYS


def rolling_main(arguments=None):
    rolling_command = argparse.ArgumentParser(description='业务单据复演')
    rolling_command.add_argument('--source',type=Path,default=rolling_DEFAULT_INPUT)
    rolling_command.add_argument('--clock',type=Path,default=rolling_DEFAULT_CLOCK)
    rolling_actions = rolling_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        rolling_actions.add_parser(name)
    for name in ('plan','compare','export'):
        rolling_task = rolling_actions.add_parser(name)
        rolling_task.add_argument('--capacity',type=int,default=rolling_BASE_CAPACITY)
        rolling_task.add_argument('--unavailable',action='append',default=[])
        for field in rolling_FIELD_KEYS:
            rolling_task.add_argument('--margin-'+field,type=float,default=0.0,dest='margin_'+field)
        if name=='export':
            rolling_task.add_argument('destination',type=Path)
    rolling_detail = rolling_actions.add_parser('record')
    rolling_detail.add_argument('reference')
    rolling_config = rolling_command.parse_args(arguments)
    try:
        session = Session(rolling_config.source,rolling_config.clock)
        if rolling_config.command in ('plan','compare','export'):
            profile = rolling_coerce_profile({field:getattr(rolling_config,'margin_'+field) for field in rolling_FIELD_KEYS})
        else:
            profile = rolling_coerce_profile(None)
        if rolling_config.command=='evidence':
            report=session.evidence()
        elif rolling_config.command=='rejections':
            report=session.rejection_manifest()
        elif rolling_config.command=='record':
            report=session.explain(rolling_config.reference)
        elif rolling_config.command=='plan':
            report=session.document(rolling_config.capacity,rolling_config.unavailable,profile)
        elif rolling_config.command=='compare':
            report=session.difference(rolling_config.capacity,rolling_config.unavailable,profile)
        else:
            key,plan,_=session.preview(rolling_config.capacity,rolling_config.unavailable,profile)
            rolling_export=rolling_export_plan(plan,key)
            rolling_config.destination.write_bytes(rolling_export.contents)
            report={'sha256':rolling_export.sha256,'rows':rolling_export.row_count,'file':str(rolling_config.destination)}
    except (ValueError,KeyError,OSError) as rolling_error:
        rolling_command.exit(2,f'{rolling_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    rolling_main()
