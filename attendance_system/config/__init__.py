try:
    import pymysql

    # Satisfy Django 5.1+ mysqlclient version check when running via PyMySQL
    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()
except ImportError:
    pass
