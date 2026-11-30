#!/usr/bin/env python3

# This adapts sys.path to include all relevant packages
import context

# Testing tools
from mock_gobject import timer_manager

# our own packages
from base import TestSystemCalcBase
from delegates import SourceTimers

# Monkey patching for unit tests
import patches

# Time travel patch
SourceTimers._get_time = lambda *a: (timer_manager.time / 1000)

CHARGER_OFF = 0
CHARGER_FAULT = 2
CHARGER_BULK = 3
CHARGER_ABSORPTION = 4
CHARGER_FLOAT = 5

class TestChargerSystemState(TestSystemCalcBase):
	""" /SystemState/State for systems with standalone AC chargers, eg. a
	    Phoenix Smart or Blue Smart IP22 charger. """
	vebus = 'com.victronenergy.vebus.ttyO1'
	battery = 'com.victronenergy.battery.ttyO2'
	settings = 'com.victronenergy.settings'
	charger = 'com.victronenergy.charger.ttyO3'
	charger2 = 'com.victronenergy.charger.ttyO4'

	def __init__(self, methodName='runTest'):
		TestSystemCalcBase.__init__(self, methodName)

	def _add_charger(self, service, state, instance=0, connected=True):
		self._add_device(service, product_name='Charger', connected=connected,
			values={
				'/DeviceInstance': instance,
				'/State': state,
				'/Dc/0/Voltage': 12.6,
				'/Dc/0/Current': 10.0,
				'/Dc/1/Voltage': None,
				'/Dc/1/Current': None,
				'/Dc/2/Voltage': None,
				'/Dc/2/Current': None,
			})

	def _add_multi(self, state=9, assistant_id=None):
		self._add_device(self.vebus, product_name='Multi',
			values={
				'/Ac/ActiveIn/L1/P': 0,
				'/Ac/ActiveIn/ActiveInput': 0xF0,
				'/Ac/ActiveIn/Connected': 0,
				'/Ac/Out/L1/P': 100,
				'/Dc/0/Voltage': 12.6,
				'/Dc/0/Current': -8,
				'/DeviceInstance': 0,
				'/Hub4/AssistantId': assistant_id,
				'/Hub4/Sustain': 0,
				'/Dc/0/MaxChargeCurrent': None,
				'/Soc': 53.2,
				'/State': state,
				'/VebusMainState': 9,
				'/BatteryOperationalLimits/MaxChargeVoltage': None,
				'/BatteryOperationalLimits/MaxChargeCurrent': None,
				'/BatteryOperationalLimits/MaxDischargeCurrent': None,
				'/BatteryOperationalLimits/BatteryLowVoltage': None,
				'/Bms/AllowToCharge': None,
				'/Bms/AllowToDischarge': None})

	def test_no_charger(self):
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_single_charger(self):
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_BULK})

		self._monitor.set_value(self.charger, '/State', CHARGER_FLOAT)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_FLOAT})

		self._monitor.set_value(self.charger, '/State', CHARGER_OFF)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_charger_without_state(self):
		self._add_charger(self.charger, None)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_disconnected_charger_ignored(self):
		self._add_charger(self.charger, CHARGER_BULK, connected=False)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_charger_removed(self):
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_BULK})

		self._remove_device(self.charger)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_multiple_chargers_lowest_instance_wins(self):
		self._add_charger(self.charger2, CHARGER_FLOAT, instance=2)
		self._add_charger(self.charger, CHARGER_ABSORPTION, instance=1)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_ABSORPTION})

	def test_multiple_chargers_some_off(self):
		# The charger with the lowest instance is off, the other is charging
		self._add_charger(self.charger, CHARGER_OFF, instance=1)
		self._add_charger(self.charger2, CHARGER_BULK, instance=2)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_BULK})

	def test_multiple_chargers_all_off(self):
		self._add_charger(self.charger, CHARGER_OFF, instance=1)
		self._add_charger(self.charger2, CHARGER_OFF, instance=2)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_multiple_chargers_fault_first(self):
		self._add_charger(self.charger, CHARGER_BULK, instance=1)
		self._add_charger(self.charger2, CHARGER_FAULT, instance=2)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_FAULT})

	def test_multiple_chargers_disconnected_fault_ignored(self):
		self._add_charger(self.charger, CHARGER_BULK, instance=1)
		self._add_charger(self.charger2, CHARGER_FAULT, instance=2,
			connected=False)
		self._update_values()
		self._check_values({'/SystemState/State': CHARGER_BULK})

	def test_vebus_has_precedence(self):
		self._add_multi(state=9) # Inverting
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': 9})

	def test_vebus_off_has_precedence(self):
		self._add_multi(state=0) # Off
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': 0})

	def test_ess_has_precedence(self):
		self._add_multi(state=9, assistant_id=5)
		self._add_device(self.battery, product_name='battery', values={
			'/Dc/0/Voltage': 12.4,
			'/Dc/0/Current': -5.6,
			'/Dc/0/Power': -69.4,
			'/Soc': 53.2,
			'/Info/MaxChargeVoltage': 13.5,
			'/Info/ChargeRequest': 0})
		self._add_device(self.settings, values={
			'/Settings/CGwacs/BatteryLife/State': 2,
			'/Settings/SystemSetup/MaxChargeCurrent': None,
			'/Settings/CGwacs/MaxDischargePower': None})
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': 0x100}) # Discharging

	def test_inverter_has_precedence(self):
		self._add_device('com.victronenergy.inverter.ttyO5',
			product_name='Inverter',
			values={'/State': 9, '/DeviceInstance': 5})
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': 9})

	def test_acsystem_has_precedence(self):
		self._add_device('com.victronenergy.acsystem.socketcan_can0_vi0_uc1',
			product_name='Multi RS',
			values={'/State': 9, '/Ess/Sustain': 0, '/DeviceInstance': 6})
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({'/SystemState/State': 9})

		self._monitor.set_value('com.victronenergy.acsystem.socketcan_can0_vi0_uc1',
			'/Ess/Sustain', 1)
		self._update_values()
		self._check_values({'/SystemState/State': 0x101}) # Sustain

	def test_charger_does_not_change_dc_power(self):
		# The charger state must not alter the energy balance: charger DC
		# power is still accounted once, in /Dc/Charger/Power only.
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values()
		self._check_values({
			'/Dc/Charger/Power': 126.0,
			'/Dc/InverterCharger/Power': None,
		})

	def test_source_timers_charger_only(self):
		# A charging standalone charger is not time spent on the inverter.
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values(20000)
		self._check_values({
			'/SystemState/State': CHARGER_BULK,
			'/Timers/TimeOnInverter': 0,
			'/Timers/TimeOff': 20,
		})

	def test_source_timers_inverter_unchanged(self):
		self._add_device('com.victronenergy.acsystem.socketcan_can0_vi0_uc1',
			product_name='Multi RS',
			values={'/State': 9, '/Ess/Sustain': 0, '/DeviceInstance': 6})
		self._add_charger(self.charger, CHARGER_BULK)
		self._update_values(20000)
		self._check_values({
			'/SystemState/State': 9,
			'/Timers/TimeOnInverter': 20,
			'/Timers/TimeOff': 0,
		})
