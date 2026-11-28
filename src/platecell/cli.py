import argparse
import json
from pathlib import Path
from .workflow import Session,plating_DEFAULT_INPUT,plating_DEFAULT_CLOCK
from .profile import plating_BASE_CAPACITY
from .plating_issuebook.service import plating_export_plan


def plating_main(arguments=None):
    plating_command = argparse.ArgumentParser(description='业务单据复演')
    plating_command.add_argument('--source',type=Path,default=plating_DEFAULT_INPUT)
    plating_command.add_argument('--clock',type=Path,default=plating_DEFAULT_CLOCK)
    plating_actions = plating_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        plating_actions.add_parser(name)
    for name in ('plan','compare','export'):
        plating_task = plating_actions.add_parser(name)
        plating_task.add_argument('--capacity',type=int,default=plating_BASE_CAPACITY)
        plating_task.add_argument('--unavailable',action='append',default=[])
        if name=='export':
            plating_task.add_argument('destination',type=Path)
    plating_detail = plating_actions.add_parser('record')
    plating_detail.add_argument('reference')
    plating_config = plating_command.parse_args(arguments)
    try:
        session = Session(plating_config.source,plating_config.clock)
        if plating_config.command=='evidence':
            report=session.evidence()
        elif plating_config.command=='rejections':
            report=session.rejection_manifest()
        elif plating_config.command=='record':
            report=session.explain(plating_config.reference)
        elif plating_config.command=='plan':
            report=session.document(plating_config.capacity,plating_config.unavailable)
        elif plating_config.command=='compare':
            report=session.difference(plating_config.capacity,plating_config.unavailable)
        else:
            key,plan,_=session.preview(plating_config.capacity,plating_config.unavailable)
            plating_export=plating_export_plan(plan,key)
            plating_config.destination.write_bytes(plating_export.contents)
            report={'sha256':plating_export.sha256,'rows':plating_export.row_count,'file':str(plating_config.destination)}
    except (ValueError,KeyError,OSError) as plating_error:
        plating_command.exit(2,f'{plating_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    plating_main()
