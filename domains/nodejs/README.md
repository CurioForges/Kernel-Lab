# Node lab fixture

`node_observer_parameters` runs with native Node and an unmodified Node SDK from
the same candidate source as the Kernel. Provide the absolute path to
`sdk/nodejs/index.js` in `LAB_NODE_SDK` and the expected canonical-LF SHA-256
from the pinned source in `LAB_NODE_SDK_CANONICAL_SHA256`. The runner validates
the hash before executing the SDK and reports both the raw file and canonical
hashes plus the Node runtime version. Missing inputs are an infrastructure
result, not a product failure. The Python wheel remains an input because the
fixture uses a Python worker as an independent source of events.
