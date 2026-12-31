# SPDX-License-Identifier: MIT
# Copyright (c) 2021 SeedSigner; MIT, see ../LICENSE.SeedSigner.
# Formatting adapted from kdmukAI-bot/seedsigner fd9ba8fc766f715668bc37fbb5485499def9e52f.
# Source-backed native contract; upstream source/notice pinned in provenance.
from seedsigner_port.decode_platform import dependency as _dependency, FeatureUnavailable

"""Transaction display contracts; original Views/parser still decide/sign."""
NAMES = {
    'PSBTOverviewScreen',
    'PSBTMathScreen',
    'PSBTAddressDetailsScreen',
    'PSBTChangeDetailsScreen',
    'PSBTOpReturnScreen',
    'PSBTFinalizeScreen',
}


def review_lines(cfg, lines):
    cfg.pop('initial_selected_index', None)
    cfg['read_first'] = True
    cfg['text'] = '\n'.join(lines)
    return ('button_list_screen', cfg)


def configure(name, a, cfg):
    settings = _dependency('seedsigner.models.settings', 'Settings').get_instance()
    network = settings.get_value(
        _dependency('seedsigner.models.settings', 'SettingsConstants').SETTING__NETWORK
    )
    for field in (
        'input_amount',
        'spend_amount',
        'fee_amount',
        'change_amount',
        'amount',
        'burn_amount',
    ):
        if field in a and (type(a[field]) is not int or a[field] < 0):
            raise ValueError('Invalid transaction amount: ' + field)
    cfg['is_bottom_list'] = True
    if name == 'PSBTOverviewScreen':
        cfg['top_nav']['title'] = _dependency('gettext', 'gettext')('Review Transaction')
        cfg['button_list'] = [_dependency('gettext', 'gettext')('Review details')]
        amount = a['spend_amount'] if a.get('destination_addresses') else a['change_amount']
        cfg['btc_amount'] = _dependency('seedsigner_port.psbt_formatting', 'btc_amount_from_sats')(
            amount
        )
        for field in (
            'num_inputs',
            'num_self_transfer_outputs',
            'num_change_outputs',
            'has_op_return',
            'is_high_fee_tx',
        ):
            cfg[field] = a.get(field, False if field.startswith(('has_', 'is_')) else 0)
        outputs = a.get('op_return_amounts') or []
        if any((type(v) is not int or v < 0 for v in outputs)):
            raise ValueError('Invalid OP_RETURN amount')
        cfg['has_op_return'] = bool(outputs)
        cfg['destination_addresses'] = a.get('destination_addresses') or []
        cfg['labels'] = {
            'input_n': _dependency('gettext', 'gettext')('input {}'),
            'one_input': _dependency('gettext', 'gettext')('1 input'),
            'recipient_n': _dependency('gettext', 'gettext')('recipient {}'),
            'recipient_1': _dependency('gettext', 'gettext')('recipient 1'),
            'recipient_singular': _dependency('gettext', 'gettext')('recipient'),
            'ellipsis_series': '...',
            'self_transfer': _dependency('gettext', 'gettext')('self-transfer'),
            'fee': _dependency('gettext', 'gettext')('fee')
            + (' (!)' if a.get('is_high_fee_tx') else ''),
            'op_return': 'OP_RETURN (!)' if any(outputs) else 'OP_RETURN',
            'change': _dependency('gettext', 'gettext')('change'),
        }
        return ('psbt_overview_screen', cfg)
    if name == 'PSBTMathScreen':
        cfg['top_nav']['title'] = _dependency('gettext', 'gettext')('Transaction Math')
        cfg['button_list'] = [_dependency('gettext', 'gettext')('Review recipients')]
        if a.get('burn_amount'):
            fee_label = _dependency('gettext', 'gettext')('fee') + (
                ' (!)' if a.get('is_high_fee_tx') else ''
            )
            return review_lines(
                cfg,
                [
                    _dependency('gettext', 'gettext')('Inputs')
                    + '  '
                    + _dependency('seedsigner_port.psbt_formatting', 'format_sats')(
                        a['input_amount']
                    )
                    + ' sats',
                    '- '
                    + _dependency('gettext', 'gettext')('Recipients')
                    + '  '
                    + _dependency('seedsigner_port.psbt_formatting', 'format_sats')(
                        a['spend_amount']
                    )
                    + ' sats',
                    '- '
                    + _dependency('gettext', 'gettext')('Burned')
                    + ' (!)  '
                    + _dependency('seedsigner_port.psbt_formatting', 'format_sats')(
                        a['burn_amount']
                    )
                    + ' sats',
                    '- '
                    + fee_label
                    + '  '
                    + _dependency('seedsigner_port.psbt_formatting', 'format_sats')(a['fee_amount'])
                    + ' sats',
                    '= '
                    + _dependency('gettext', 'gettext')('Change')
                    + '  '
                    + _dependency('seedsigner_port.psbt_formatting', 'format_sats')(
                        a['change_amount']
                    )
                    + ' sats',
                ],
            )
        btc = a['input_amount'] > 1000000
        number = (
            _dependency('seedsigner_port.psbt_formatting', 'format_btc')
            if btc
            else _dependency('seedsigner_port.psbt_formatting', 'format_sats')
        )
        cfg['amounts'] = {
            'input': number(a['input_amount']),
            'spend': number(a['spend_amount']),
            'fee': str(a['fee_amount'])
            if btc
            else _dependency('seedsigner_port.psbt_formatting', 'format_sats')(a['fee_amount']),
            'change': number(a['change_amount']),
        }
        cfg['denomination'] = 'btc' if btc else 'sats'
        cfg['num_recipients'] = a['num_recipients']
        cfg['is_high_fee_tx'] = bool(a.get('is_high_fee_tx'))
        cfg['labels'] = {
            'inputs': _dependency('seedsigner_port.psbt_screens', 'ngettext')(
                'input', 'inputs', a['num_inputs']
            ),
            'recipients': _dependency('seedsigner_port.psbt_screens', 'ngettext')(
                'recipient', 'recipients', a['num_recipients']
            ),
            'fee': _dependency('gettext', 'gettext')('fee')
            + (' (!)' if a.get('is_high_fee_tx') else ''),
            'change': _dependency('gettext', 'gettext')('{} change').format(
                _dependency('gettext', 'gettext')('btc')
                if btc
                else _dependency('gettext', 'gettext')('sats')
            ),
        }
        return ('psbt_math_screen', cfg)
    if name in ('PSBTAddressDetailsScreen', 'PSBTChangeDetailsScreen'):
        cfg['btc_amount'] = _dependency('seedsigner_port.psbt_formatting', 'btc_amount_from_sats')(
            a['amount']
        )
        cfg['address'] = a['address']
        cfg['network'] = network
        if name == 'PSBTAddressDetailsScreen':
            return ('psbt_address_details_screen', cfg)
        kind = (
            _dependency('gettext', 'gettext')('change address')
            if a.get('is_change_derivation_path', True)
            else _dependency('gettext', 'gettext')('receive address')
        )
        cfg['address_type_label'] = (
            kind
            + ' '
            + _dependency('gettext', 'gettext')('#')
            + str(a.get('derivation_path_addr_index', 0))
        )
        state = a['render_change_as']
        if type(state) is not int or state not in (0, 1, 2):
            raise ValueError('Unknown change verification state')
        cfg['is_verified'] = state == 2
        cfg['verified_text'] = _dependency('gettext', 'gettext')('Address verified!')
        if state == 1 or a.get('is_address_index_beyond_window'):
            lines = [
                cfg['address_type_label'],
                a['address'],
                _dependency('seedsigner_port.psbt_formatting', 'format_sats')(a['amount'])
                + ' sats',
            ]
            if state == 1:
                lines.insert(0, _dependency('gettext', 'gettext')('Unverified address') + ' (!)')
            if state == 2:
                lines.append(cfg['verified_text'])
            if a.get('is_address_index_beyond_window'):
                lines.insert(
                    0,
                    _dependency('gettext', 'gettext')('Distant index {}').format(
                        '#' + str(a['derivation_path_addr_index'])
                    ),
                )
            return review_lines(cfg, lines)
        return ('psbt_change_details_screen', cfg)
    if name == 'PSBTOpReturnScreen':
        data = a['op_return_data']
        try:
            text = data.decode('utf-8')
            if '\x00' in text:
                raise UnicodeError('NUL is not visible text')
            preview = text[:80]
            omitted = len(data) - len(preview.encode())
            cfg['text'] = (
                preview if preview else _dependency('gettext', 'gettext')('Empty OP_RETURN')
            )
        except UnicodeError:
            omitted = max(0, len(data) - 80)
            cfg['hex'] = data[:80].hex()
            cfg['hex_label'] = _dependency('gettext', 'gettext')('raw hex data')
        if omitted or a.get('burn_amount'):
            lines = []
            if a.get('burn_amount'):
                lines.append(
                    _dependency('gettext', 'gettext')('Burns {} sats').format(
                        _dependency('seedsigner_port.psbt_formatting', 'format_sats')(
                            a['burn_amount']
                        )
                    )
                    + ' (!)'
                )
            lines.append(
                cfg.get('text')
                or _dependency('gettext', 'gettext')('raw hex data') + '\n' + cfg['hex']
            )
            if omitted:
                lines.append(_dependency('gettext', 'gettext')('{} bytes omitted').format(omitted))
            return review_lines(cfg, lines)
        return ('psbt_op_return_screen', cfg)
    if name == 'PSBTFinalizeScreen':
        cfg.pop('initial_selected_index', None)
        cfg['top_nav']['title'] = _dependency('gettext', 'gettext')('Sign Transaction')
        cfg['status_type'] = 'custom'
        cfg['icon'] = '\ue921'
        cfg['icon_color'] = '#409CFF'
        cfg['warning_edges'] = False
        lines = [_dependency('gettext', 'gettext')('Click to approve this transaction')]
        if a.get('is_rbf'):
            lines.append(_dependency('gettext', 'gettext')('Replaceable (RBF)'))
        if a.get('locktime_text'):
            lines.append(a['locktime_text'])
        cfg['text'] = '\n\n'.join(lines)
        return ('large_icon_status_screen', cfg)
    raise NotImplementedError(name)
