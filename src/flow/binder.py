"""Keep callers and lesson overrides on the same grammar instance."""
import sys
from rulelab.flow import binder

sys.modules[__name__] = binder
