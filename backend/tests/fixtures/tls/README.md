# Public localhost TLS test fixture

`public-localhost.pem` contains CPython's **public test certificate and known public
private key**, copied verbatim from the
[CPython v3.14.0 test fixture](https://raw.githubusercontent.com/python/cpython/v3.14.0/Lib/test/certdata/keycert.pem).
It is not a project credential. Never use this key for a real service, Portal,
deployment, production trust store or private connection.

SHA256 of the complete PEM file:
`7b5b8ea34c11ccb76e0b10e8ab01252d7f835a4f3e7c8bfe93d1c43b0b133fda`.
The fixture certificate has a localhost subject alternative name and validity
from 2024 to 2408. The complete upstream license is retained in
`CPYTHON-LICENSE.txt`; its
[upstream source](https://raw.githubusercontent.com/python/cpython/v3.14.0/LICENSE)
belongs to the same tag.

The performance acceptance tests bind an owned TLS peer to an ephemeral
`127.0.0.1` port and connect using `localhost`. Only a dedicated test client
`SSLContext` trusts this certificate; hostname and certificate validation remain
enabled. The tests never modify host trust or install certificates, and all
peer read/write/handshake/shutdown and task-cleanup waits have finite bounds.
The wrong IP hostname and ordinary default CA contexts must refuse TLS before
the application peer receives any synthetic credential or HTTP request.

The fixture proves local verified TLS and real pinned transport observations. It
does not establish compatibility with a live Portal or a production certificate
chain.
