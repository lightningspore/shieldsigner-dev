"""Transaction display contracts; original Views/parser still decide/sign."""
from gettext import gettext as _,ngettext
from formatting import btc_amount_from_sats,format_btc,format_sats
NAMES={'PSBTOverviewScreen','PSBTMathScreen','PSBTAddressDetailsScreen','PSBTChangeDetailsScreen','PSBTOpReturnScreen','PSBTFinalizeScreen'}

def review_lines(cfg,lines):
    cfg.pop('initial_selected_index',None)
    cfg['read_first']=True
    cfg['text']='\n'.join(lines)
    return 'button_list_screen',cfg


def configure(name,a,cfg):
    from seedsigner.models.settings import Settings,SettingsConstants as C
    settings=Settings.get_instance();network=settings.get_value(C.SETTING__NETWORK)
    for field in ('input_amount','spend_amount','fee_amount','change_amount','amount','burn_amount'):
        if field in a and (type(a[field]) is not int or a[field]<0):raise ValueError('Invalid transaction amount: '+field)
    cfg['is_bottom_list']=True
    if name=='PSBTOverviewScreen':
        cfg['top_nav']['title']=_('Review Transaction');cfg['button_list']=[_('Review details')]
        amount=a['spend_amount'] if a.get('destination_addresses') else a['change_amount']
        cfg['btc_amount']=btc_amount_from_sats(amount)
        for field in ('num_inputs','num_self_transfer_outputs','num_change_outputs','has_op_return','is_high_fee_tx'):
            cfg[field]=a.get(field,False if field.startswith(('has_','is_')) else 0)
        outputs=a.get('op_return_amounts') or []
        if any(type(v) is not int or v<0 for v in outputs):
            raise ValueError('Invalid OP_RETURN amount')
        cfg['has_op_return']=bool(outputs)
        cfg['destination_addresses']=a.get('destination_addresses') or []
        cfg['labels']={'input_n':_('input {}'),'one_input':_('1 input'),'recipient_n':_('recipient {}'),'recipient_1':_('recipient 1'),'recipient_singular':_('recipient'),'ellipsis_series':'...','self_transfer':_('self-transfer'),'fee':_('fee')+(' (!)' if a.get('is_high_fee_tx') else ''),'op_return':'OP_RETURN (!)' if any(outputs) else 'OP_RETURN','change':_('change')}
        return 'psbt_overview_screen',cfg
    if name=='PSBTMathScreen':
        cfg['top_nav']['title']=_('Transaction Math');cfg['button_list']=[_('Review recipients')]
        if a.get('burn_amount'):
            fee_label=_('fee')+(' (!)' if a.get('is_high_fee_tx') else '')
            return review_lines(cfg,[
                _('Inputs')+'  '+format_sats(a['input_amount'])+' sats',
                '- '+_('Recipients')+'  '+format_sats(a['spend_amount'])+' sats',
                '- '+_('Burned')+' (!)  '+format_sats(a['burn_amount'])+' sats',
                '- '+fee_label+'  '+format_sats(a['fee_amount'])+' sats',
                '= '+_('Change')+'  '+format_sats(a['change_amount'])+' sats'])
        btc=a['input_amount']>1_000_000
        number=format_btc if btc else format_sats
        cfg['amounts']={'input':number(a['input_amount']),'spend':number(a['spend_amount']),'fee':str(a['fee_amount']) if btc else format_sats(a['fee_amount']),'change':number(a['change_amount'])}
        cfg['denomination']='btc' if btc else 'sats';cfg['num_recipients']=a['num_recipients'];cfg['is_high_fee_tx']=bool(a.get('is_high_fee_tx'))
        cfg['labels']={'inputs':ngettext('input','inputs',a['num_inputs']),'recipients':ngettext('recipient','recipients',a['num_recipients']),'fee':_('fee')+(' (!)' if a.get('is_high_fee_tx') else ''),'change':_('{} change').format(_('btc') if btc else _('sats'))}
        return 'psbt_math_screen',cfg
    if name in ('PSBTAddressDetailsScreen','PSBTChangeDetailsScreen'):
        cfg['btc_amount']=btc_amount_from_sats(a['amount']);cfg['address']=a['address'];cfg['network']=network
        if name=='PSBTAddressDetailsScreen':return 'psbt_address_details_screen',cfg
        kind=_('change address') if a.get('is_change_derivation_path',True) else _('receive address')
        cfg['address_type_label']=kind+' '+_('#')+str(a.get('derivation_path_addr_index',0))
        state=a['render_change_as']
        if type(state) is not int or state not in (0,1,2):
            raise ValueError('Unknown change verification state')
        cfg['is_verified']=state==2
        cfg['verified_text']=_('Address verified!')
        if state==1 or a.get('is_address_index_beyond_window'):
            lines=[cfg['address_type_label'],a['address'],format_sats(a['amount'])+' sats']
            if state==1:
                lines.insert(0,_('Unverified address')+' (!)')
            if state==2:
                lines.append(cfg['verified_text'])
            if a.get('is_address_index_beyond_window'):
                lines.insert(0,_('Distant index {}').format('#'+str(a['derivation_path_addr_index'])))
            return review_lines(cfg,lines)
        return 'psbt_change_details_screen',cfg
    if name=='PSBTOpReturnScreen':
        data=a['op_return_data']
        try:
            text=data.decode('utf-8',errors='strict')
            if '\0' in text:raise UnicodeError('NUL is not visible text')
            preview=text[:80]
            omitted=len(data)-len(preview.encode())
            cfg['text']=preview if preview else _('Empty OP_RETURN')
        except UnicodeError:
            omitted=max(0,len(data)-80)
            cfg['hex']=data[:80].hex();cfg['hex_label']=_('raw hex data')
        if omitted or a.get('burn_amount'):
            lines=[]
            if a.get('burn_amount'):
                lines.append(_('Burns {} sats').format(format_sats(a['burn_amount']))+' (!)')
            lines.append(cfg.get('text') or _('raw hex data')+'\n'+cfg['hex'])
            if omitted:
                lines.append(_('{} bytes omitted').format(omitted))
            return review_lines(cfg,lines)
        return 'psbt_op_return_screen',cfg
    if name=='PSBTFinalizeScreen':
        cfg.pop('initial_selected_index',None)  # Read overflowing approval details before focusing Sign.
        cfg['top_nav']['title']=_('Sign Transaction')
        cfg['status_type']='custom';cfg['icon']='\ue921';cfg['icon_color']='#409CFF';cfg['warning_edges']=False
        lines=[_('Click to approve this transaction')]
        if a.get('is_rbf'):lines.append(_('Replaceable (RBF)'))
        if a.get('locktime_text'):lines.append(a['locktime_text'])
        cfg['text']='\n\n'.join(lines)
        return 'large_icon_status_screen',cfg
    raise NotImplementedError(name)
