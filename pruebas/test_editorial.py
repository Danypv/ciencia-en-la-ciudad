import unittest
from cosechador.editorial import seleccionar

class Editorial(unittest.TestCase):
 def test_bajas_y_restauracion(self):
  fichas=[{'portal':'p','revista_ruta':'r','id':'1','doi':'10.1/a'},{'portal':'q','revista_ruta':'s','id':'2'}]
  sources=[{'id':'p','activo':True,'modo':'todo'},{'id':'q','activo':False}]
  self.assertEqual(len(seleccionar(fichas,sources,{})),1)
  for rules in [{'exclude_articles':['10.1/a']},{'exclude_journals':['p/r']},{'exclude_portals':['p']}]:self.assertEqual(seleccionar(fichas,sources,rules),[])
  self.assertEqual(seleccionar(fichas,[],{}),[])
  self.assertEqual(seleccionar(fichas,[{'id':'p','modo':'sets','sets':['otra']}],{}),[])
 def test_retirada_total(self):
  self.assertEqual(seleccionar([{'portal':'p','id':'1'}],[{'id':'p'}],{'withdraw_all':True}),[])
 def test_altas_manuales_y_borrado(self):
  rule={'articles':[{'id':'a','title':'Título','url':'https://revista.org/a','year':2026}]}
  self.assertEqual(seleccionar([],[],rule)[0]['titulo'],{'es':'Título'})
  self.assertEqual(seleccionar([],[],{'articles':[]}),[])
 def test_indice_vacio_valido(self):
  import tempfile
  from pathlib import Path
  from cosechador.construir_indice import construir
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); result=construir(root/'datos',root/'sitio',portales=[])
   self.assertEqual(result['publicaciones'],0)
   self.assertTrue((root/'sitio/pagefind/pagefind.js').exists())

 def test_campos_vaciados_en_el_editor(self):
  self.assertEqual(seleccionar([],[],{'exclude_portals':None,'exclude_journals':None,'exclude_articles':None,'articles':None}),[])
