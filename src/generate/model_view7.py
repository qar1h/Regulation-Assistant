"""S9: the input text of revision 7 (`VIEW7_VERSION`): revision 6, with a note for passages whose validity is not settled.

A second instance of `model_view6`. Its notes are looked up by state, and two states are new (`status_layer2`). Instructions, output
format and every other row stay the same, and a question that touches none of these passages gets the text of revision 6 to the letter.
As there, a note gives no day: the answer tells the days from the register.
"""
from src.generate import model_view6 as _V6
from src.generate.claim_check3 import revised

VIEW7_VERSION = "s9-model-view-7"
NOTES = {("validity_unresolved", False): "These sources are limited in time. Whether they applied at this time is not established.",
         ("validity_unresolved", True): "One provision of these sources is limited in time. Whether it applied at this time is not established.",
         ("own_end_passed", False): "These sources are about a period that had ended.",
         ("own_end_passed", True): "One provision of these sources is about a period that had ended."}
V6 = revised(_V6, VIEW6_VERSION=VIEW7_VERSION, TEMPORARY={**_V6.TEMPORARY, **NOTES})
render, check, Evidence6 = V6.render, V6.check, V6.Evidence6
