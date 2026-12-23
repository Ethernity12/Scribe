from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from modules.configs.instance import InstanceConfiguration


engine = create_async_engine(InstanceConfiguration().db_url)
new_session = async_sessionmaker(engine, expire_on_commit=False)