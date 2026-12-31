# SPDX-License-Identifier: MIT
# Public fixtures only. Exercise the original Views and native screen adapters.
import json, hashlib
from seedsigner_port.psbt_parser import PSBTParser
from seedsigner_port.screen_contracts import configuration
import ui
from seedsigner_port import view_seed, view_psbt
from seedsigner_port.settings_store import SettingsConstants as C
from seedsigner_port.controller import Controller
from seedsigner_port.renderer import Renderer

Renderer._instance = None
Controller._instance = None
c = Controller.get_instance()
from embit.descriptor import Descriptor
from embit import bip32
from seedsigner_port.embit_utils import is_supported_multisig_descriptor

keys = []
for i in range(3):
    root = bip32.HDKey.from_seed(bytes([i]) * 32)
    path = '48h/0h/' + str(i) + 'h/2h'
    keys.append(
        '['
        + root.my_fingerprint.hex()
        + '/'
        + path
        + ']'
        + root.derive('m/' + path).to_public().to_base58()
        + '/<0;1>/*'
    )
desc = Descriptor.from_string('wsh(sortedmulti(2,' + ','.join(keys) + '))')
assert is_supported_multisig_descriptor(desc)
assert desc.derive(0, branch_index=0).address() != desc.derive(0, branch_index=1).address()
c.multisig_wallet_descriptor = desc
destination = view_seed.VerifyMultisigWalletDescriptorView().run()
assert destination.View_cls is view_seed.MultisigWalletDescriptorView


class Review:
    is_multisig = True
    num_change_outputs = 1
    inputs_ok = False

    def verify_multisig_descriptor(self, d):
        PSBTParser.verify_multisig_descriptor(self, d)

    def _descriptor_owns_our_inputs(self, d):
        return self.inputs_ok

    def _verify_change_against_descriptor(self, d):
        PSBTParser._verify_change_against_descriptor(self, d)

    def verify_multisig_output(self, d, index):
        return False

    def get_change_data(self, index):
        assert index == 0
        return {'verified_derivation_path': [1, 0]}


c.psbt_parser = Review()
for d, expected in (
    (
        Descriptor.from_string('wsh(multi(2,' + ','.join(keys) + '))'),
        view_seed.UnsupportedMultisigDescriptorView,
    ),
    (desc, view_psbt.PSBTInputDescriptorMismatchView),
    (desc, view_psbt.PSBTAddressVerificationFailedView),
):
    c.multisig_wallet_descriptor = d
    result = view_seed.VerifyMultisigWalletDescriptorView().run()
    assert result.View_cls is expected
    assert c.multisig_wallet_descriptor is None
    print('@@PASS', expected.__name__)
    if d is desc:
        c.psbt_parser.inputs_ok = True
c.psbt_parser = None
assert view_seed.parse_blind_seedkeeper_label('BlInD:public') == ('public', True)


class Source:
    passphrase_source_requests_blind = True
    passphrase_origin = 'manual'


blind = view_seed.SeedReviewPassphraseView._should_blind
assert not blind(Source, C.OPTION__ENABLED)
Source.passphrase_origin = 'qr'
assert blind(Source, C.OPTION__ENABLED)
assert not blind(Source, C.BLIND_PASSPHRASE__AUTO)
Source.passphrase_origin = 'seedkeeper'
assert blind(Source, C.BLIND_PASSPHRASE__AUTO)

ui.init()
ui.overlays(0, 0)
frames = set()


def show(name, needle, **args):
    builder, cfg = configuration(name, dict(title='Public review', button_data=['Next'], **args))
    encoded = json.dumps(cfg)
    assert needle in encoded and 'PUBLIC_SECRET' not in encoded
    ui.render(builder, encoded)
    digest = hashlib.sha256(ui.framebuffer()).hexdigest()
    assert digest not in frames
    frames.add(digest)
    print('@@PASS', name, digest)


show(
    'SeedReviewPassphraseScreen',
    'Hidden Passphrase',
    passphrase='PUBLIC_SECRET' * 10,
    should_blind=True,
    fingerprint_without='12345678',
    fingerprint_with='90abcdef',
)
for state, needle in enumerate(('is_verified', 'Unverified address', 'Distant index')):
    show(
        'PSBTChangeDetailsScreen',
        needle,
        render_change_as=state,
        address=desc.derive(200, branch_index=1).address(),
        amount=12345,
        derivation_path_addr_index=200,
        is_address_index_beyond_window=state == 2,
    )
show(
    'PSBTMathScreen',
    'Burned',
    input_amount=1000,
    spend_amount=700,
    fee_amount=50,
    change_amount=200,
    burn_amount=50,
)
show('PSBTOpReturnScreen', 'bytes omitted', op_return_data=b'\xff' * 120, burn_amount=50)
from seedsigner_port import view_settings
from seedsigner_port.settings_store import Settings


class Rendered(Exception):
    pass


def capture(cls, **args):
    if cls.__name__ == 'SettingsButtonListScreen':
        builder, cfg = configuration('ButtonListScreen', args)
    else:
        builder, cfg = cls(**args).configuration()
    labels = cfg['button_list']
    assert [row['label'] for row in labels] == expected_labels
    ui.render(builder, json.dumps(cfg))
    print('@@PASS settings', labels)
    raise Rendered()


for entry, default, expected_labels in (
    (None, None, ['Change Gap Limit', 'Max Fee Rate', 'Unusual Multisig Paths', 'OP_RETURN Burn']),
    ('msig_key_paths', 'block', ['Block', 'Warn', 'Off']),
    ('op_return_burn', 'block', ['Block', 'Warn']),
    ('blind_passphrase', 'auto', ['Off', 'Auto', 'On']),
):
    if entry:
        assert Settings.get_instance().get_value(entry) == default
        view = view_settings.SettingsEntryUpdateSelectionView(entry)
    else:
        view = view_settings.SettingsMenuView(visibility=C.VISIBILITY__PSBT_SAFETY)
    view.run_screen = capture
    try:
        view.run()
    except Rendered:
        continue
    raise AssertionError('Expected settings screen')


class Paths:
    has_nonstandard_key_paths = True
    inputs_match_descriptor = False
    key_paths_acknowledged = False
    key_path_irregularity = PSBTParser.KEY_PATHS__NONSTANDARD


def policy():
    return view_psbt.key_path_review_policy(Paths, Settings.get_instance())


assert policy() == 'block'
Paths.key_path_irregularity = PSBTParser.KEY_PATHS__MIXED_ACCOUNTS
assert policy() == 'warn'
Paths.key_paths_acknowledged = True
assert policy() is None
Paths.key_paths_acknowledged = False
Paths.inputs_match_descriptor = True
assert policy() is None
ui.overlays(5)
print('@@UPSTREAM_REVIEW_PASS')
