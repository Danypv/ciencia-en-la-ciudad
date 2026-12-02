import json
import shutil
import tempfile
import unittest
from pathlib import Path
from cosechador import sobre, configuracion

class Sobre(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.site=Path(self.tmp.name)
  for name in ['index.html','metodo.html']:shutil.copy(configuracion.RAIZ/'sitio'/name,self.site/name)
  self.data=json.loads((configuracion.RAIZ/'config/sobre.json').read_text())
 def page(self,name='metodo.html'):return (self.site/name).read_text()
 def test_actualizacion_compartida(self):
  self.data['navigation_label']='Conoce el buscador';self.data['title']='Un nuevo título';self.data['intro']='Descripción de prueba'
  self.data['sections'][0]['title']='Propósito actualizado'
  sobre.render(self.site,self.data)
  self.assertEqual(self.page().count('Propósito actualizado'),2)
  self.assertEqual(self.page('index.html').count('Conoce el buscador'),3)
  self.assertIn('<title>Un nuevo título · La ciencia en la ciudad</title>',self.page())
  self.assertIn('content="Descripción de prueba"',self.page())
 def test_bajas_sin_textos_ni_anclas_residuales(self):
  self.data['navigation_label']='';self.data['footer_note']=''
  self.data['sections']=[s for s in self.data['sections'] if s['id'] not in {'corpus','revistas','correcciones'}]
  sobre.render(self.site,self.data)
  self.assertNotIn('id="corpus"',self.page());self.assertNotIn('href="#corpus"',self.page())
  self.assertNotIn('href="metodo.html#revistas"',self.page('index.html'))
  self.assertNotIn('href="metodo.html"',self.page('index.html'))
  self.assertNotIn('Los datos vienen de los portales',self.page('index.html'))
  self.assertNotIn('id="tabla-revistas"',self.page())
 def test_contenido_vacio_y_reposicion(self):
  section=self.data['sections'][0];section['body']='<p></p>';section['continuation']=None
  sobre.render(self.site,self.data);self.assertNotIn('id="proposito"',self.page())
  section['body']='<p>Texto recuperado</p>';sobre.render(self.site,self.data)
  self.assertIn('href="#proposito"',self.page());self.assertIn('Texto recuperado',self.page())
 def test_nuevo_apartado_y_datos_automaticos(self):
  self.data['sections'].append({'title':'Preguntas frecuentes','body':'<p>Una respuesta</p>'})
  sobre.render(self.site,self.data)
  self.assertIn('id="preguntas-frecuentes"',self.page());self.assertIn('id="tabla-revistas"',self.page())
  self.assertIn('id="cita-buscador"',self.page());self.assertIn('id="v-version"',self.page())
 def test_sanitizado_y_formulario_vaciado(self):
  self.assertEqual(sobre.limpiar('<script>mal()</script><p onclick="mal()">Bien</p>'),'<p>Bien</p>')
  sobre.render(self.site,{'sections':None,'navigation_label':None})
  self.assertNotIn('id="proposito"',self.page());self.assertNotIn('Cómo se hizo',self.page())
 def test_revistas_editables_sin_perder_la_tabla(self):
  section=next(s for s in self.data['sections'] if s['id']=='revistas')
  section['body']='<p>Una explicación nueva.</p>'
  section['continuation']='<p><a href="datos/revistas.json">Lista para consultar</a></p>'
  self.data['journals']['show_summary']=False
  self.data['journals']['columns']['journal']='Nombre de la revista'
  sobre.render(self.site,self.data)
  self.assertIn('Una explicación nueva.',self.page())
  self.assertIn('Lista para consultar',self.page())
  self.assertIn('Nombre de la revista</th>',self.page())
  self.assertNotIn('id="revistas-resumen"',self.page())
  self.assertIn('id="tabla-revistas"',self.page())
  section['continuation']=''
  sobre.render(self.site,self.data)
  self.assertNotIn('Lista para consultar',self.page())
  self.assertNotIn('Descargar la lista en JSON',self.page())
  self.data['journals']['show_summary']=True
  sobre.render(self.site,self.data)
  self.assertIn('id="revistas-resumen"',self.page())
 def test_retirar_y_reponer_bloque_automatico(self):
  section=next(s for s in self.data['sections'] if s['id']=='revistas')
  section.update(body='',continuation='',automatic_enabled=False)
  sobre.render(self.site,self.data)
  self.assertNotIn('id="revistas"',self.page())
  self.assertNotIn('href="#revistas"',self.page())
  self.assertNotIn('href="metodo.html#revistas"',self.page('index.html'))
  section['automatic_enabled']=True
  self.data['journals']['show_table']=False
  sobre.render(self.site,self.data)
  self.assertIn('id="revistas-resumen"',self.page())
  self.assertNotIn('id="tabla-revistas"',self.page())
  self.data['journals']['show_table']=True
  sobre.render(self.site,self.data)
  self.assertIn('id="tabla-revistas"',self.page())
  self.assertIn('href="#revistas"',self.page())
  self.data['journals'].update(show_table=False,show_summary=False)
  sobre.render(self.site,self.data)
  self.assertNotIn('id="revistas"',self.page())
  self.assertNotIn('href="#revistas"',self.page())
