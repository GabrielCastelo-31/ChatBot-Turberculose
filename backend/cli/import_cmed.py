"""CLI de importação offline da tabela CMED/Anvisa para o PostgreSQL."""
from ..adapters.catalog.cmed_postgres import main

if __name__ == "__main__":
    main()
