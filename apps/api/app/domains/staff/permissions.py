"""What each staff role may do: the matrix in docs/mockups/backoffice/08-team-audit, exactly.

Every role can open the backoffice and read masked data. Everything else is a permission checked
in the API by `require_permission` (app/api/v1/staff_deps.py), never only in the UI.
"""

from __future__ import annotations

from enum import StrEnum

from app.domains.staff.models import StaffRole


class Permission(StrEnum):
    VERIFY_CRECI = "creci.verify"  # Verificar CRECI
    HANDLE_CAPTURES = "captures.handle"  # Indicar corretor e tratar captações
    EXPORT_CONTACTS = "contacts.export"  # Exportar contatos (CSV)
    MODERATE_LISTINGS = "listings.moderate"  # Moderar e pausar anúncios
    REVEAL_CONTACTS = "contacts.reveal"  # Ver telefone e e-mail completos
    VIEW_AS_CUSTOMER = "accounts.view_as"  # Ver como o cliente
    MANAGE_BILLING = "billing.manage"  # Assinaturas, faturas e links de pagamento
    MANAGE_STAFF = "staff.manage"  # Convidar equipe e mudar papéis
    # Not in the mockup matrix (decided with the product owner on 21/11/2026):
    VIEW_AUDIT = "audit.view"  # everyone except Leitura
    EXPORT_AUDIT = "audit.export"  # Admin only
    # Broker prospecting (BO17-BO22), matrix in docs/prompts/PROMPT_PROSPECTING_BUILD.md. Separate
    # from the customer-data permissions above: operations and finance reveal customers'
    # contacts, not prospects'.
    PROSPECTING_VIEW = "prospecting.view"  # Fila, 360, histórico de importação
    PROSPECTING_FUNNEL = "prospecting.funnel"  # Funil e experimento (BO20)
    PROSPECTING_REVEAL = "prospecting.reveal"  # Ver contato completo de um prospect
    PROSPECTING_WORK = "prospecting.work"  # Eventos, notas, tarefas e rascunhos
    PROSPECTING_SEND = "prospecting.send"  # Aprovar e enviar (um ou lote até 20)
    PROSPECTING_SEND_LARGE_BATCH = "prospecting.send_large_batch"  # Lote acima de 20
    PROSPECTING_MANAGE = "prospecting.manage"  # Responsável, quadrante, estacionar, suprimir
    PROSPECTING_REVIEW_MATCHES = "prospecting.review_matches"  # Revisar enriquecimento
    PROSPECTING_IMPORT = "prospecting.import"  # Importar base (BO21)
    PROSPECTING_ADMIN = "prospecting.admin"  # Acesso do Claude, limites, pesos, modo alcance
    PROSPECTING_EXPORT = "prospecting.export"  # Exportar os dados de um prospect (LGPD)
    MCP_CONNECT = "mcp.connect"  # Conectar o próprio Claude (MCP)
    # Casvitta Viagens: the host verification queue (no mockup; TRAVEL_PLAN.md §6).
    TRAVEL_HOSTS_VIEW = "travel.hosts.view"  # Ver anfitriões e a fila de verificação
    TRAVEL_HOSTS_VERIFY = "travel.hosts.verify"  # Abrir documentos, aprovar e recusar
    # Indexed supply (BO32-BO39), matrix in docs/prompts/PROMPT_SUPPLY_CRAWLER_BUILD.md §10.
    SUPPLY_VIEW = "supply.view"  # Ruas-alvo, fila, fontes e execuções
    SUPPLY_MANAGE = "supply.manage"  # Adicionar e pausar ruas-alvo, importar o CSV
    SUPPLY_ADMIN = "supply.admin"  # Ligar e desligar fontes e portais (kill switches)


P = Permission

_PROSPECTING_COMMERCIAL = {
    P.PROSPECTING_VIEW,
    P.PROSPECTING_FUNNEL,
    P.PROSPECTING_REVEAL,
    P.PROSPECTING_WORK,
    P.PROSPECTING_SEND,
    P.PROSPECTING_MANAGE,
    P.PROSPECTING_REVIEW_MATCHES,
    P.MCP_CONNECT,
}
_SUPPLY_WORK = {P.SUPPLY_VIEW, P.SUPPLY_MANAGE}
_PROSPECTING_OPERATIONS = {
    P.PROSPECTING_VIEW,
    P.PROSPECTING_FUNNEL,
    P.PROSPECTING_REVIEW_MATCHES,
    P.PROSPECTING_IMPORT,
    P.MCP_CONNECT,
}

ROLE_PERMISSIONS: dict[StaffRole, frozenset[Permission]] = {
    StaffRole.ADMIN: frozenset(Permission),
    StaffRole.OPERATIONS: frozenset(
        _PROSPECTING_OPERATIONS
        | _SUPPLY_WORK
        | {
            P.VERIFY_CRECI,
            P.HANDLE_CAPTURES,
            P.EXPORT_CONTACTS,
            P.MODERATE_LISTINGS,
            P.REVEAL_CONTACTS,
            P.VIEW_AS_CUSTOMER,
            P.VIEW_AUDIT,
            P.TRAVEL_HOSTS_VIEW,
            P.TRAVEL_HOSTS_VERIFY,
        }
    ),
    StaffRole.COMMERCIAL: frozenset(
        _PROSPECTING_COMMERCIAL
        | _SUPPLY_WORK
        | {
            P.HANDLE_CAPTURES,
            P.EXPORT_CONTACTS,
            P.REVEAL_CONTACTS,
            P.VIEW_AUDIT,
            P.TRAVEL_HOSTS_VIEW,
        }
    ),
    StaffRole.FINANCE: frozenset(
        {
            P.REVEAL_CONTACTS,
            P.VIEW_AS_CUSTOMER,
            P.MANAGE_BILLING,
            P.VIEW_AUDIT,
            P.PROSPECTING_FUNNEL,
            P.MCP_CONNECT,
        }
    ),
    StaffRole.READ_ONLY: frozenset(
        {
            P.PROSPECTING_VIEW,
            P.PROSPECTING_FUNNEL,
            P.MCP_CONNECT,
            P.TRAVEL_HOSTS_VIEW,
            P.SUPPLY_VIEW,
        }
    ),
}

# Permissions that only read. Leitura holds these and nothing else; "can write anything" checks
# (notes on accounts) look past them.
READ_ONLY_PERMISSIONS: frozenset[Permission] = frozenset(
    {P.PROSPECTING_VIEW, P.PROSPECTING_FUNNEL, P.MCP_CONNECT, P.TRAVEL_HOSTS_VIEW, P.SUPPLY_VIEW}
)


def writes_anything(permissions: frozenset[Permission]) -> bool:
    return bool(permissions - READ_ONLY_PERMISSIONS)


# Actions that also need a recent proof of identity (email link or re-auth code).
SENSITIVE: frozenset[Permission] = frozenset(
    {
        P.EXPORT_CONTACTS,
        P.REVEAL_CONTACTS,
        P.VIEW_AS_CUSTOMER,
        P.MANAGE_STAFF,
        P.EXPORT_AUDIT,
        P.PROSPECTING_REVEAL,
        P.PROSPECTING_EXPORT,
    }
)


def permissions_for(role: StaffRole) -> frozenset[Permission]:
    return ROLE_PERMISSIONS[role]
