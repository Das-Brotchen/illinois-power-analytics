from geoalchemy2 import Geometry
from sqlalchemy import Column, Float, Integer, String

from app.database import Base


class PowerPlant(Base):
    __tablename__ = "power_plants"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    capacity_mw = Column(Float)
    primary_fuel = Column(String)
    owner = Column(String, nullable=True)
    geom = Column(Geometry("POINT", srid=4326))
    generation_gwh_2013 = Column(Float, nullable=True)
    generation_gwh_2014 = Column(Float, nullable=True)
    generation_gwh_2015 = Column(Float, nullable=True)
    generation_gwh_2016 = Column(Float, nullable=True)
    generation_gwh_2017 = Column(Float, nullable=True)
    generation_gwh_2018 = Column(Float, nullable=True)
    generation_gwh_2019 = Column(Float, nullable=True)


class County(Base):
    __tablename__ = "counties"
    id = Column(Integer, primary_key=True)
    geoid = Column(String, unique=True)
    name = Column(String)
    geom = Column(Geometry("POLYGON", srid=4326))
